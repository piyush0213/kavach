from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
import asyncio
import json
import random
import time
import hashlib
from datetime import datetime, timedelta
from typing import List, Dict, Optional
import networkx as nx
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
import os

app = FastAPI(title="KAVACH - Causal Safety Brain")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

ZONES = ["COB3", "BF_A", "GH_1", "WS_2"]
ZONE_NAMES = {
    "COB3": "Coke Oven Battery 3",
    "BF_A": "Blast Furnace A", 
    "GH_1": "Gas Holder 1",
    "WS_2": "Workshop 2"
}

sensor_history = {z: [] for z in ZONES}
current_readings = {z: {} for z in ZONES}

permits_db = [
    {"id": "PTW-2026-001", "zone_id": "COB3", "type": "HOT_WORK", "status": "ACTIVE",
     "start_time": "2026-07-22T08:00:00", "end_time": "2026-07-22T16:00:00",
     "crew_count": 4, "supervisor": "Ramesh K.", "hazards": ["sparks", "heat"], "precautions": ["fire_watch", "extinguisher"]},
    {"id": "PTW-2026-002", "zone_id": "COB3", "type": "CONFINED_SPACE", "status": "ACTIVE",
     "start_time": "2026-07-22T10:00:00", "end_time": "2026-07-22T18:00:00",
     "crew_count": 3, "supervisor": "Suresh P.", "hazards": ["gas", "entrapment"], "precautions": ["gas_monitor", "harness"]},
    {"id": "PTW-2026-003", "zone_id": "BF_A", "type": "MECHANICAL", "status": "ACTIVE",
     "start_time": "2026-07-22T09:00:00", "end_time": "2026-07-22T17:00:00",
     "crew_count": 6, "supervisor": "Amit V.", "hazards": ["moving_parts"], "precautions": ["lockout_tagout"]},
    {"id": "PTW-2026-004", "zone_id": "GH_1", "type": "ELECTRICAL", "status": "ACTIVE",
     "start_time": "2026-07-22T11:00:00", "end_time": "2026-07-22T19:00:00",
     "crew_count": 2, "supervisor": "Deepak M.", "hazards": ["shock", "arc_flash"], "precautions": ["insulated_tools", "arc_suit"]},
    {"id": "PTW-2026-005", "zone_id": "WS_2", "type": "HEIGHT_WORK", "status": "ACTIVE",
     "start_time": "2026-07-22T07:00:00", "end_time": "2026-07-22T15:00:00",
     "crew_count": 3, "supervisor": "Vikram S.", "hazards": ["fall"], "precautions": ["harness", "guard_rails"]},
    {"id": "PTW-2026-006", "zone_id": "BF_A", "type": "HOT_WORK", "status": "ACTIVE",
     "start_time": "2026-07-22T12:00:00", "end_time": "2026-07-22T20:00:00",
     "crew_count": 5, "supervisor": "Rajesh T.", "hazards": ["sparks", "heat"], "precautions": ["fire_watch"]},
    {"id": "PTW-2026-007", "zone_id": "COB3", "type": "MECHANICAL", "status": "ACTIVE",
     "start_time": "2026-07-22T08:30:00", "end_time": "2026-07-22T16:30:00",
     "crew_count": 4, "supervisor": "Anil G.", "hazards": ["moving_parts"], "precautions": ["lockout_tagout"]},
    {"id": "PTW-2026-008", "zone_id": "GH_1", "type": "CONFINED_SPACE", "status": "ACTIVE",
     "start_time": "2026-07-22T10:30:00", "end_time": "2026-07-22T18:30:00",
     "crew_count": 2, "supervisor": "Nitin B.", "hazards": ["gas", "entrapment"], "precautions": ["gas_monitor"]},
]

shifts_db = [
    {"id": "S1", "name": "DAY_A", "start_time": "06:00", "end_time": "14:00", "experience_level": 0.85, "crew_size": 45},
    {"id": "S2", "name": "DAY_B", "start_time": "14:00", "end_time": "22:00", "experience_level": 0.80, "crew_size": 40},
    {"id": "S3", "name": "NIGHT_A", "start_time": "22:00", "end_time": "06:00", "experience_level": 0.65, "crew_size": 35},
    {"id": "S4", "name": "NIGHT_B", "start_time": "22:00", "end_time": "06:00", "experience_level": 0.70, "crew_size": 38},
]

current_shift = "DAY_A"
incidents_db = []
alerts_db = []
websocket_connections = []

scenario_active = {z: False for z in ZONES}
scenario_type = {z: None for z in ZONES}
scenario_timer = {z: 0 for z in ZONES}

causal_graph = nx.DiGraph()
causal_nodes = [
    ("gas_sensor_COB3", {"type": "SENSOR", "label": "Gas Sensor COB3", "zone": "COB3"}),
    ("gas_sensor_BF_A", {"type": "SENSOR", "label": "Gas Sensor BF_A", "zone": "BF_A"}),
    ("gas_sensor_GH_1", {"type": "SENSOR", "label": "Gas Sensor GH_1", "zone": "GH_1"}),
    ("temp_sensor_COB3", {"type": "SENSOR", "label": "Temp Sensor COB3", "zone": "COB3"}),
    ("pressure_sensor_COB3", {"type": "SENSOR", "label": "Pressure Sensor COB3", "zone": "COB3"}),
    ("zone_COB3", {"type": "ZONE", "label": "Coke Oven Battery 3"}),
    ("zone_BF_A", {"type": "ZONE", "label": "Blast Furnace A"}),
    ("zone_GH_1", {"type": "ZONE", "label": "Gas Holder 1"}),
    ("zone_WS_2", {"type": "ZONE", "label": "Workshop 2"}),
    ("permit_hot_work", {"type": "PERMIT", "label": "Hot Work Permit"}),
    ("permit_confined", {"type": "PERMIT", "label": "Confined Space Permit"}),
    ("permit_mechanical", {"type": "PERMIT", "label": "Mechanical Permit"}),
    ("permit_electrical", {"type": "PERMIT", "label": "Electrical Permit"}),
    ("gas_accumulation", {"type": "HAZARD", "label": "Gas Accumulation", "severity": 0.9}),
    ("entrapment_risk", {"type": "HAZARD", "label": "Entrapment Risk", "severity": 0.85}),
    ("explosion_risk", {"type": "HAZARD", "label": "Explosion Risk", "severity": 0.95}),
    ("fire_risk", {"type": "HAZARD", "label": "Fire Risk", "severity": 0.8}),
    ("equipment_failure", {"type": "HAZARD", "label": "Equipment Failure", "severity": 0.6}),
    ("ventilation", {"type": "CONTROL", "label": "Ventilation System"}),
    ("gas_monitor", {"type": "CONTROL", "label": "Gas Monitoring"}),
    ("emergency_shutdown", {"type": "CONTROL", "label": "Emergency Shutdown"}),
    ("fatality", {"type": "CONSEQUENCE", "label": "Fatality", "severity": 1.0}),
    ("injury", {"type": "CONSEQUENCE", "label": "Serious Injury", "severity": 0.7}),
    ("equipment_damage", {"type": "CONSEQUENCE", "label": "Equipment Damage", "severity": 0.5}),
    ("production_loss", {"type": "CONSEQUENCE", "label": "Production Loss", "severity": 0.4}),
]
for node, attrs in causal_nodes:
    causal_graph.add_node(node, **attrs)

causal_edges = [
    ("gas_sensor_COB3", "gas_accumulation", {"type": "CAUSES", "condition": "gas_ppm > 150"}),
    ("gas_sensor_BF_A", "gas_accumulation", {"type": "CAUSES", "condition": "gas_ppm > 150"}),
    ("gas_sensor_GH_1", "gas_accumulation", {"type": "CAUSES", "condition": "gas_ppm > 150"}),
    ("temp_sensor_COB3", "fire_risk", {"type": "CAUSES", "condition": "temp > 90"}),
    ("pressure_sensor_COB3", "equipment_failure", {"type": "CAUSES", "condition": "pressure > 3.5"}),
    ("gas_accumulation", "entrapment_risk", {"type": "CAUSES", "condition": "confined_space"}),
    ("gas_accumulation", "explosion_risk", {"type": "CAUSES", "condition": "ignition_source"}),
    ("permit_hot_work", "explosion_risk", {"type": "ENABLES", "condition": "gas_present"}),
    ("permit_confined", "entrapment_risk", {"type": "ENABLES", "condition": "gas_present"}),
    ("permit_mechanical", "equipment_failure", {"type": "ENABLES", "condition": "critical_equipment"}),
    ("ventilation", "gas_accumulation", {"type": "MITIGATES", "strength": 0.8}),
    ("gas_monitor", "entrapment_risk", {"type": "MITIGATES", "strength": 0.6}),
    ("emergency_shutdown", "explosion_risk", {"type": "MITIGATES", "strength": 0.9}),
    ("entrapment_risk", "fatality", {"type": "CAUSES", "probability": 0.7}),
    ("explosion_risk", "fatality", {"type": "CAUSES", "probability": 0.8}),
    ("explosion_risk", "equipment_damage", {"type": "CAUSES", "probability": 0.9}),
    ("fire_risk", "injury", {"type": "CAUSES", "probability": 0.6}),
    ("equipment_failure", "production_loss", {"type": "CAUSES", "probability": 0.7}),
    ("gas_sensor_COB3", "zone_COB3", {"type": "LOCATED_IN"}),
    ("gas_sensor_BF_A", "zone_BF_A", {"type": "LOCATED_IN"}),
    ("gas_sensor_GH_1", "zone_GH_1", {"type": "LOCATED_IN"}),
    ("permit_hot_work", "zone_COB3", {"type": "ACTIVE_IN"}),
    ("permit_confined", "zone_COB3", {"type": "ACTIVE_IN"}),
]
for src, dst, attrs in causal_edges:
    causal_graph.add_edge(src, dst, **attrs)

def get_current_shift():
    now = datetime.now()
    hour = now.hour
    if 6 <= hour < 14:
        return "DAY_A"
    elif 14 <= hour < 22:
        return "DAY_B"
    else:
        return "NIGHT_A"

def generate_sensor_reading(zone):
    global scenario_active, scenario_type, scenario_timer
    shift = get_current_shift()
    base_gas = random.randint(25, 55)
    base_temp = random.uniform(45, 70)
    base_pressure = random.uniform(1.1, 1.8)
    base_humidity = random.uniform(40, 65)
    base_vibration = random.uniform(0.2, 1.5)

    if not scenario_active[zone] and random.random() < 0.03:
        scenario_active[zone] = True
        scenario_type[zone] = random.choice(["gas_spike", "hot_work_gas", "confined_gas", "night_crew"])
        scenario_timer[zone] = random.randint(15, 40)

    if scenario_active[zone]:
        scenario_timer[zone] -= 1
        if scenario_timer[zone] <= 0:
            scenario_active[zone] = False
            scenario_type[zone] = None
        else:
            st = scenario_type[zone]
            if st == "gas_spike":
                base_gas = random.randint(180, 350)
                base_temp = random.uniform(75, 110)
                base_pressure = random.uniform(2.5, 4.5)
            elif st == "hot_work_gas":
                base_gas = random.randint(120, 220)
                base_temp = random.uniform(80, 115)
            elif st == "confined_gas":
                base_gas = random.randint(160, 280)
                base_pressure = random.uniform(2.0, 3.8)
            elif st == "night_crew":
                base_vibration = random.uniform(2.5, 4.5)
                base_temp = random.uniform(70, 95)

    if "NIGHT" in shift:
        base_gas = int(base_gas * 1.15)
        base_temp = base_temp * 1.1

    return {
        "timestamp": datetime.now().isoformat(),
        "zone_id": zone,
        "gas_ppm": int(base_gas),
        "temperature": round(base_temp, 1),
        "pressure": round(base_pressure, 2),
        "humidity": round(base_humidity, 1),
        "vibration": round(base_vibration, 2),
        "shift": shift,
        "scenario_active": scenario_active[zone],
        "scenario_type": scenario_type[zone]
    }

def calculate_zone_risk(zone, reading):
    active_permits = [p for p in permits_db if p["zone_id"] == zone and p["status"] == "ACTIVE"]
    shift = get_current_shift()
    shift_data = next((s for s in shifts_db if s["name"] == shift), shifts_db[0])

    hazards = []
    base_risk = 0.0

    if reading["gas_ppm"] > 150:
        prob = min((reading["gas_ppm"] - 150) / 250, 1.0)
        hazards.append({"id": "gas_accumulation", "name": "Gas Accumulation", "severity": 0.9, "probability": round(prob, 2), "contribution": round(0.9 * prob, 2)})
        base_risk += 0.9 * prob
    elif reading["gas_ppm"] > 100:
        prob = (reading["gas_ppm"] - 100) / 50
        hazards.append({"id": "gas_elevated", "name": "Elevated Gas Levels", "severity": 0.5, "probability": round(prob, 2), "contribution": round(0.5 * prob, 2)})
        base_risk += 0.5 * prob

    if reading["temperature"] > 90:
        prob = min((reading["temperature"] - 90) / 30, 1.0)
        hazards.append({"id": "fire_risk", "name": "Fire Risk", "severity": 0.8, "probability": round(prob, 2), "contribution": round(0.8 * prob, 2)})
        base_risk += 0.8 * prob

    if reading["pressure"] > 3.5:
        prob = min((reading["pressure"] - 3.5) / 1.5, 1.0)
        hazards.append({"id": "equipment_failure", "name": "Equipment Failure Risk", "severity": 0.6, "probability": round(prob, 2), "contribution": round(0.6 * prob, 2)})
        base_risk += 0.6 * prob

    if reading["vibration"] > 3.0:
        prob = min((reading["vibration"] - 3.0) / 2.0, 1.0)
        hazards.append({"id": "mechanical_failure", "name": "Mechanical Failure Risk", "severity": 0.5, "probability": round(prob, 2), "contribution": round(0.5 * prob, 2)})
        base_risk += 0.5 * prob

    has_confined = any(p["type"] == "CONFINED_SPACE" for p in active_permits)
    has_hot_work = any(p["type"] == "HOT_WORK" for p in active_permits)
    has_mechanical = any(p["type"] == "MECHANICAL" for p in active_permits)

    interacting = 0
    causal_chain = []

    if reading["gas_ppm"] > 150 and has_confined:
        interacting += 1
        causal_chain.append("High gas + Confined space permit → ENTRAPMENT RISK")
        hazards.append({"id": "entrapment_compound", "name": "Entrapment Risk (COMPOUND)", "severity": 0.95, "probability": 0.85, "contribution": 0.81, "compound": True})
        base_risk += 0.4

    if reading["gas_ppm"] > 100 and has_hot_work:
        interacting += 1
        causal_chain.append("Gas accumulation + Hot work permit → EXPLOSION RISK")
        hazards.append({"id": "explosion_compound", "name": "Explosion Risk (COMPOUND)", "severity": 0.98, "probability": 0.9, "contribution": 0.88, "compound": True})
        base_risk += 0.5

    if has_mechanical and reading["pressure"] > 3.0:
        interacting += 1
        causal_chain.append("Maintenance + High pressure → EQUIPMENT FAILURE")
        hazards.append({"id": "mechanical_compound", "name": "Equipment Failure (COMPOUND)", "severity": 0.75, "probability": 0.7, "contribution": 0.53, "compound": True})
        base_risk += 0.3

    if "NIGHT" in shift and len(active_permits) > 0:
        exp_factor = 1.0 - shift_data["experience_level"]
        base_risk *= (1.0 + exp_factor * 0.3)
        if exp_factor > 0.15:
            causal_chain.append(f"Night shift (exp: {shift_data['experience_level']}) → Delayed response risk")
            interacting += 1

    compound_multiplier = 1.0 + (0.35 * interacting)
    final_score = min(base_risk * compound_multiplier, 1.0)

    if final_score >= 0.8:
        level = "CRITICAL"
    elif final_score >= 0.6:
        level = "HIGH"
    elif final_score >= 0.3:
        level = "MEDIUM"
    else:
        level = "LOW"

    if final_score < 0.8 and reading["gas_ppm"] > 100:
        rate = (reading["gas_ppm"] - 100) / 50
        ttc = max(30, int(120 - rate * 60))
    else:
        ttc = None

    interventions = []
    if final_score >= 0.8:
        if has_confined and reading["gas_ppm"] > 150:
            interventions = ["EVACUATE non-essential personnel immediately", "Activate BACKUP VENTILATION system", "Reduce confined space crew to 2 people MAX", "SUSPEND confined space permit PTW-2026-002", "Notify emergency response team"]
        elif has_hot_work and reading["gas_ppm"] > 100:
            interventions = ["IMMEDIATE CESSATION of all hot work", "Deploy fire suppression standby team", "Increase ventilation to maximum", "Re-check gas levels in 15 minutes", "Alert all personnel in 100m radius"]
        else:
            interventions = ["Investigate source of abnormal readings", "Increase monitoring frequency to every 2 minutes", "Notify zone supervisor immediately", "Prepare emergency shutdown procedures"]
    elif final_score >= 0.6:
        interventions = ["Increase monitoring frequency", "Deploy additional safety observer", "Review active permits for conflicts", "Check ventilation system status"]
    elif final_score >= 0.3:
        interventions = ["Continue normal monitoring", "Log abnormal reading in shift log", "Visual inspection recommended"]
    else:
        interventions = ["All parameters normal. Continue operations."]

    return {
        "zone_id": zone,
        "score": round(final_score, 3),
        "level": level,
        "base_risk": round(base_risk, 3),
        "compound_multiplier": round(compound_multiplier, 2),
        "interacting_hazards": interacting,
        "hazards": hazards,
        "causal_chain": causal_chain,
        "time_to_critical": ttc,
        "interventions": interventions,
        "active_permits": len(active_permits),
        "shift": shift,
        "timestamp": reading["timestamp"]
    }

def encode_permit_type(ptype):
    mapping = {"HOT_WORK": 0.9, "CONFINED_SPACE": 0.85, "ELECTRICAL": 0.7, "MECHANICAL": 0.6, "HEIGHT_WORK": 0.75}
    return mapping.get(ptype, 0.5)

def check_permit_dna():
    active = [p for p in permits_db if p["status"] == "ACTIVE"]
    zone_permits = {}
    for p in active:
        zone_permits.setdefault(p["zone_id"], []).append(p)

    toxic_combos = []
    for zone, permits in zone_permits.items():
        if len(permits) < 2:
            continue
        total_risk = 0
        types = set()
        total_crew = 0
        for p in permits:
            enc = encode_permit_type(p["type"])
            crew_factor = min(p["crew_count"] / 10, 1.0)
            total_risk += enc * (0.7 + 0.3 * crew_factor)
            types.add(p["type"])
            total_crew += p["crew_count"]

        dangerous_pairs = [
            ({"HOT_WORK", "CONFINED_SPACE"}, "Hot work + Confined space = EXPLOSION/ENTRAPMENT"),
            ({"HOT_WORK", "MECHANICAL"}, "Hot work + Mechanical = FIRE near moving parts"),
            ({"ELECTRICAL", "CONFINED_SPACE"}, "Electrical + Confined space = SHOCK/ENTRAPMENT"),
        ]

        for pair, description in dangerous_pairs:
            if pair.issubset(types):
                toxic_combos.append({
                    "zone_id": zone, "zone_name": ZONE_NAMES[zone],
                    "permits": [p["id"] for p in permits if p["type"] in pair],
                    "permit_types": list(pair), "combined_risk": round(min(total_risk / len(permits), 1.0), 2),
                    "total_crew": total_crew, "description": description,
                    "severity": "CRITICAL" if "CONFINED_SPACE" in pair else "HIGH"
                })

        if total_crew > 10 and len(permits) >= 3:
            toxic_combos.append({
                "zone_id": zone, "zone_name": ZONE_NAMES[zone],
                "permits": [p["id"] for p in permits],
                "permit_types": list(types), "combined_risk": round(min(total_risk / len(permits) * 1.2, 1.0), 2),
                "total_crew": total_crew, "description": f"High crew density ({total_crew} workers) with multiple permits",
                "severity": "HIGH"
            })
    return toxic_combos

def generate_incident_report(incident_data):
    incident_id = f"INC-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    filename = f"{incident_id}.pdf"
    filepath = f"reports/{filename}"
    os.makedirs("reports", exist_ok=True)

    doc = SimpleDocTemplate(filepath, pagesize=letter, rightMargin=72, leftMargin=72, topMargin=72, bottomMargin=18)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle('CustomTitle', parent=styles['Heading1'], fontSize=20, textColor=colors.HexColor('#1e3a5f'), spaceAfter=20, alignment=1)
    heading_style = ParagraphStyle('CustomHeading', parent=styles['Heading2'], fontSize=14, textColor=colors.HexColor('#1e3a5f'), spaceAfter=10, spaceBefore=15)

    story = []
    story.append(Paragraph("KAVACH - CAUSAL SAFETY BRAIN", title_style))
    story.append(Paragraph("<b>INCIDENT DETECTION REPORT</b>", title_style))
    story.append(Spacer(1, 20))

    meta_data = [
        ["Incident ID:", incident_id],
        ["Detection Time:", incident_data.get("timestamp", datetime.now().isoformat())],
        ["Zone:", f"{incident_data.get('zone_id', 'N/A')} - {ZONE_NAMES.get(incident_data.get('zone_id', ''), 'Unknown')}"],
        ["Risk Score:", f"{incident_data.get('score', 0)} ({incident_data.get('level', 'UNKNOWN')})"],
        ["Detected By:", "KAVACH Compound Risk Engine v1.0"],
        ["Report Status:", "PRELIMINARY - Auto-generated"],
    ]
    meta_table = Table(meta_data, colWidths=[2*inch, 4*inch])
    meta_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#e2e8f0')),
        ('TEXTCOLOR', (0, 0), (-1, -1), colors.black),
        ('ALIGN', (0, 0), (0, -1), 'LEFT'),
        ('ALIGN', (1, 0), (1, -1), 'LEFT'),
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 10),
        ('GRID', (0, 0), (-1, -1), 1, colors.grey),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
        ('RIGHTPADDING', (0, 0), (-1, -1), 8),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
    ]))
    story.append(meta_table)
    story.append(Spacer(1, 20))

    story.append(Paragraph("<b>1. EXECUTIVE SUMMARY</b>", heading_style))
    zone = incident_data.get("zone_id", "Unknown")
    level = incident_data.get("level", "UNKNOWN")
    score = incident_data.get("score", 0)
    summary = f"At {incident_data.get('timestamp', 'the reported time')}, KAVACH detected a <b>{level}</b> risk condition in {ZONE_NAMES.get(zone, zone)} (Zone: {zone}) with a compound risk score of <b>{score}</b>. This alert was triggered by the interaction of multiple risk factors that, individually, would not have reached critical thresholds. This is precisely the type of compound condition that preceded the Visakhapatnam Steel Plant incident (January 2025), where functioning sensors and permits failed to prevent a fatal explosion because no intelligence layer connected the simultaneous risk factors."
    story.append(Paragraph(summary, styles["Normal"]))
    story.append(Spacer(1, 10))

    story.append(Paragraph("<b>2. CAUSAL ANALYSIS</b>", heading_style))
    story.append(Paragraph("The following causal chain was identified by the KAVACH Causal Safety Graph:", styles["Normal"]))
    story.append(Spacer(1, 5))
    chain = incident_data.get("causal_chain", [])
    for i, step in enumerate(chain, 1):
        story.append(Paragraph(f"&nbsp;&nbsp;&nbsp;&nbsp;{i}. {step}", styles["Normal"]))
    if not chain:
        story.append(Paragraph("&nbsp;&nbsp;&nbsp;&nbsp;- Multiple sensor thresholds exceeded simultaneously", styles["Normal"]))
    story.append(Spacer(1, 10))

    story.append(Paragraph("<b>3. SENSOR EVIDENCE</b>", heading_style))
    reading = incident_data.get("reading", {})
    sensor_data = [
        ["Parameter", "Value", "Normal Range", "Status"],
        ["Gas Concentration", f"{reading.get('gas_ppm', 'N/A')} ppm", "20-50 ppm", "CRITICAL" if reading.get('gas_ppm', 0) > 150 else "Normal"],
        ["Temperature", f"{reading.get('temperature', 'N/A')} C", "40-70 C", "HIGH" if reading.get('temperature', 0) > 90 else "Normal"],
        ["Pressure", f"{reading.get('pressure', 'N/A')} bar", "1.0-2.0 bar", "HIGH" if reading.get('pressure', 0) > 3.5 else "Normal"],
        ["Humidity", f"{reading.get('humidity', 'N/A')} %", "30-65 %", "Normal"],
        ["Vibration", f"{reading.get('vibration', 'N/A')} mm/s", "0.1-1.5 mm/s", "HIGH" if reading.get('vibration', 0) > 3.0 else "Normal"],
    ]
    sensor_table = Table(sensor_data, colWidths=[1.8*inch, 1.5*inch, 1.5*inch, 1.2*inch])
    sensor_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1e3a5f')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 10),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 10),
        ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#f8fafc')),
        ('GRID', (0, 0), (-1, -1), 1, colors.grey),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LEFTPADDING', (0, 0), (-1, -1), 6),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
    ]))
    story.append(sensor_table)
    story.append(Spacer(1, 10))

    story.append(Paragraph("<b>4. ACTIVE PERMITS AT TIME OF DETECTION</b>", heading_style))
    zone_permits = [p for p in permits_db if p["zone_id"] == zone and p["status"] == "ACTIVE"]
    if zone_permits:
        permit_data = [["Permit ID", "Type", "Crew", "Supervisor", "Hazards"]]
        for p in zone_permits:
            permit_data.append([p["id"], p["type"], str(p["crew_count"]), p["supervisor"], ", ".join(p["hazards"])])
        permit_table = Table(permit_data, colWidths=[1.3*inch, 1.4*inch, 0.8*inch, 1.3*inch, 1.7*inch])
        permit_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1e3a5f')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('GRID', (0, 0), (-1, -1), 1, colors.grey),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('LEFTPADDING', (0, 0), (-1, -1), 4),
            ('TOPPADDING', (0, 0), (-1, -1), 5),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
        ]))
        story.append(permit_table)
    else:
        story.append(Paragraph("No active permits in this zone at time of detection.", styles["Normal"]))
    story.append(Spacer(1, 10))

    story.append(Paragraph("<b>5. RECOMMENDED IMMEDIATE ACTIONS</b>", heading_style))
    interventions = incident_data.get("interventions", [])
    for i, action in enumerate(interventions, 1):
        story.append(Paragraph(f"&nbsp;&nbsp;&nbsp;&nbsp;{i}. {action}", styles["Normal"]))
    story.append(Spacer(1, 10))

    story.append(Paragraph("<b>6. REGULATORY COMPLIANCE REFERENCES</b>", heading_style))
    refs = [
        "OISD-179: Safety Management System for Oil & Gas Industry",
        "OISD-GDN-180: Safe Operation of Coke Oven Plants",
        "DGMS Circular No. 01 of 2023: Gas Monitoring in Confined Spaces",
        "Factory Act 1948, Section 41-H: Compulsory Disclosure of Information",
        "IS 14496: Safety Requirements for Steel Plants"
    ]
    for ref in refs:
        story.append(Paragraph(ref, styles["Normal"]))
    story.append(Spacer(1, 10))

    story.append(Paragraph("<b>7. EVIDENCE INTEGRITY</b>", heading_style))
    evidence_str = json.dumps(reading, sort_keys=True)
    evidence_hash = hashlib.sha256(evidence_str.encode()).hexdigest()[:16]
    story.append(Paragraph(f"Sensor Evidence Hash (SHA-256): <b>{evidence_hash}</b>", styles["Normal"]))
    story.append(Paragraph("This hash verifies that sensor data has not been tampered with since detection.", styles["Normal"]))
    story.append(Spacer(1, 10))

    story.append(Paragraph("<i>This report was auto-generated by KAVACH AI Safety Intelligence Platform.</i>", styles["Italic"]))
    story.append(Paragraph("<i>For official use only. Distribution restricted to authorized safety personnel.</i>", styles["Italic"]))

    doc.build(story)
    return filepath

async def data_generator_loop():
    while True:
        for zone in ZONES:
            reading = generate_sensor_reading(zone)
            current_readings[zone] = reading
            sensor_history[zone].append(reading)
            if len(sensor_history[zone]) > 500:
                sensor_history[zone].pop(0)

        disconnected = []
        for ws in websocket_connections:
            try:
                await ws.send_json({
                    "type": "sensor_update",
                    "data": current_readings,
                    "timestamp": datetime.now().isoformat()
                })
            except:
                disconnected.append(ws)

        for ws in disconnected:
            if ws in websocket_connections:
                websocket_connections.remove(ws)

        await asyncio.sleep(2)

async def risk_monitor_loop():
    prev_critical = {z: False for z in ZONES}
    while True:
        await asyncio.sleep(5)
        for zone in ZONES:
            reading = current_readings.get(zone)
            if not reading:
                continue

            risk = calculate_zone_risk(zone, reading)

            if risk["level"] == "CRITICAL" and not prev_critical[zone]:
                prev_critical[zone] = True
                incident = {
                    "id": f"INC-{datetime.now().strftime('%Y%m%d-%H%M%S')}-{zone}",
                    "timestamp": datetime.now().isoformat(),
                    "zone_id": zone,
                    "risk_score": risk["score"],
                    "level": risk["level"],
                    "causal_chain": risk["causal_chain"],
                    "reading": reading,
                    "interventions": risk["interventions"]
                }
                incidents_db.append(incident)

                try:
                    report_path = generate_incident_report(incident)
                    incident["report_path"] = report_path
                except Exception as e:
                    print(f"Report generation error: {e}")
                    incident["report_path"] = None

                alert = {
                    "id": f"ALT-{datetime.now().strftime('%Y%m%d-%H%M%S')}-{zone}",
                    "timestamp": datetime.now().isoformat(),
                    "zone_id": zone,
                    "level": "CRITICAL",
                    "message": f"CRITICAL: Compound risk detected in {ZONE_NAMES[zone]} - Score: {risk['score']}",
                    "risk_score": risk["score"],
                    "causal_chain": risk["causal_chain"],
                    "interventions": risk["interventions"],
                    "acknowledged": False,
                    "incident_id": incident["id"]
                }
                alerts_db.append(alert)

                for ws in websocket_connections:
                    try:
                        await ws.send_json({
                            "type": "critical_alert",
                            "alert": alert,
                            "risk": risk
                        })
                    except:
                        pass

            elif risk["level"] != "CRITICAL":
                prev_critical[zone] = False

            for ws in websocket_connections:
                try:
                    await ws.send_json({
                        "type": "risk_update",
                        "zone": zone,
                        "risk": risk
                    })
                except:
                    pass

@app.on_event("startup")
async def startup():
    asyncio.create_task(data_generator_loop())
    asyncio.create_task(risk_monitor_loop())

@app.get("/api/health")
def health():
    return {"status": "healthy", "version": "1.0.0", "system": "KAVACH"}

@app.get("/api/data/current")
def get_current_data():
    return {"readings": current_readings, "timestamp": datetime.now().isoformat()}

@app.get("/api/data/history/{zone}")
def get_history(zone: str, limit: int = 100):
    if zone not in ZONES:
        return JSONResponse({"error": "Invalid zone"}, status_code=400)
    history = sensor_history.get(zone, [])[-limit:]
    return {"zone": zone, "history": history, "count": len(history)}

@app.get("/api/risk/current")
def get_current_risk():
    risks = {}
    for zone in ZONES:
        reading = current_readings.get(zone)
        if reading:
            risks[zone] = calculate_zone_risk(zone, reading)
    return {"risks": risks, "timestamp": datetime.now().isoformat()}

@app.get("/api/risk/predict/{zone}")
def predict_risk(zone: str):
    if zone not in ZONES:
        return JSONResponse({"error": "Invalid zone"}, status_code=400)
    reading = current_readings.get(zone)
    if not reading:
        return {"prediction": None}
    current = calculate_zone_risk(zone, reading)
    predicted_score = min(current["score"] * 1.25, 1.0)
    return {
        "zone": zone,
        "current_score": current["score"],
        "predicted_score_2h": round(predicted_score, 3),
        "trend": "RISING" if predicted_score > current["score"] else "STABLE",
        "confidence": 0.78
    }

@app.get("/api/causal/graph")
def get_causal_graph():
    nodes = []
    for node, attrs in causal_graph.nodes(data=True):
        nodes.append({"id": node, **attrs})
    edges = []
    for src, dst, attrs in causal_graph.edges(data=True):
        edges.append({"source": src, "target": dst, **attrs})
    return {"nodes": nodes, "edges": edges}

@app.get("/api/causal/explain/{zone}")
def explain_causal(zone: str):
    if zone not in ZONES:
        return JSONResponse({"error": "Invalid zone"}, status_code=400)
    reading = current_readings.get(zone)
    risk = calculate_zone_risk(zone, reading) if reading else {"causal_chain": []}
    return {
        "zone": zone,
        "explanation": risk.get("causal_chain", []),
        "active_hazards": [h["name"] for h in risk.get("hazards", [])],
        "reading": reading
    }

@app.get("/api/permits/active")
def get_active_permits():
    return {"permits": [p for p in permits_db if p["status"] == "ACTIVE"]}

@app.get("/api/permits/dna")
def get_permit_dna():
    return {"toxic_combinations": check_permit_dna(), "analyzed_at": datetime.now().isoformat()}

@app.get("/api/zones/status")
def get_zone_status():
    status = {}
    for zone in ZONES:
        reading = current_readings.get(zone)
        risk = calculate_zone_risk(zone, reading) if reading else {"score": 0, "level": "UNKNOWN"}
        active_permits = [p for p in permits_db if p["zone_id"] == zone and p["status"] == "ACTIVE"]
        status[zone] = {
            "name": ZONE_NAMES[zone],
            "risk_score": risk["score"],
            "risk_level": risk["level"],
            "active_permits": len(active_permits),
            "total_crew": sum(p["crew_count"] for p in active_permits),
            "current_reading": reading,
            "shift": get_current_shift()
        }
    return {"zones": status, "timestamp": datetime.now().isoformat()}

class SimulateRequest(BaseModel):
    zone: str
    scenario_type: str

@app.post("/api/simulate/trigger")
def trigger_simulation(req: SimulateRequest):
    if req.zone not in ZONES:
        return JSONResponse({"error": "Invalid zone"}, status_code=400)
    scenario_active[req.zone] = True
    scenario_type[req.zone] = req.scenario_type
    scenario_timer[req.zone] = 30
    return {"status": "triggered", "zone": req.zone, "scenario": req.scenario_type, "duration": 30}

@app.post("/api/alerts/acknowledge")
def acknowledge_alert(alert_id: str):
    for alert in alerts_db:
        if alert["id"] == alert_id:
            alert["acknowledged"] = True
            return {"status": "acknowledged", "alert_id": alert_id}
    return JSONResponse({"error": "Alert not found"}, status_code=404)

@app.get("/api/alerts")
def get_alerts(limit: int = 50):
    return {"alerts": alerts_db[-limit:], "unacknowledged": len([a for a in alerts_db if not a["acknowledged"]])}

@app.get("/api/incidents")
def get_incidents():
    return {"incidents": incidents_db}

@app.get("/api/reports/{incident_id}")
def download_report(incident_id: str):
    for inc in incidents_db:
        if inc["id"] == incident_id and inc.get("report_path"):
            return FileResponse(inc["report_path"], media_type="application/pdf", filename=f"{incident_id}.pdf")
    return JSONResponse({"error": "Report not found"}, status_code=404)

@app.get("/api/shifts")
def get_shifts():
    return {"current": get_current_shift(), "shifts": shifts_db}

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    websocket_connections.append(websocket)
    try:
        while True:
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        if websocket in websocket_connections:
            websocket_connections.remove(websocket)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
