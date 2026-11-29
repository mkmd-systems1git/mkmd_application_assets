#!/usr/bin/env python3
"""
MKMD Autonomous Application Agent
Orchestrator: fetch_and_draft.py
Target Fields: Maritime Edge, Private Aviation, UHNWI Family Offices, Autonomous Startups
Constraints: $0 Cost, Zero Local Compute, 7-Day State Expiration Lifecycle
"""

import os
import re
import csv
import json
import time
import hashlib
import urllib.request
import urllib.error
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from pathlib import Path

# --- GLOBAL SYSTEM ENVIRONMENT CONFIGURATION ---
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
REPO_ROOT = Path(__file__).resolve().parent
TRACKING_CSV = REPO_ROOT / "tracking_dashboard.csv"
DRAFTS_DIR = REPO_ROOT / "drafts"

GEMINI_ENDPOINT = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    f"gemini-2.5-flash:generateContent?key={GEMINI_API_KEY}"
)


# --- STRICT 14-COLUMN AIRTABLE DATA REPLICATOR SCHEMA ---
CSV_COLUMNS = [
    "JOB_ID",
    "Date_Logged",
    "Target_Market_Sector",
    "Target_Platform",
    "Company_Name",
    "Position_Title",
    "Offered_Income_Floor",
    "Hardware_Laptop_Required",
    "Status_Tracking",
    "SCORE",
    "Problem to solve",
    "Strategic_Pitch_Angle",
    "Draft_Artifacts_Path",
    "URL"
]

# --- ASSET INGESTION LAYER (IMMUTABLE RAG VAULT) ---
def load_rag_context() -> dict:
    """
    Reads Mueni's universal application profiles and portfolio data natively.
    Treats assets as a read-only context reservoir for the evaluation brain.
    """
    resume_path = REPO_ROOT / "resume.md"
    cover_letter_path = REPO_ROOT / "cover_letter.md"
    portfolio_path = REPO_ROOT / "index.html"

    # Safely digest files, fallback seamlessly to generic strings if empty
    return {
        "resume": resume_path.read_text(encoding="utf-8") if resume_path.exists() else "Resume file unavailable.",
        "cover_letter_template": cover_letter_path.read_text(encoding="utf-8") if cover_letter_path.exists() else "",
        "portfolio": portfolio_path.read_text(encoding="utf-8") if portfolio_path.exists() else "Portfolio file unavailable."
    }

# --- INGESTION PIPELINE (STREAM & WEBHOOK CONVEYOR) ---
def fetch_rss_feed(url: str, sector_name: str) -> list:
    """
    Parses open technical developer feeds securely.
    Includes error handling and custom headers to bypass scraping blocks.
    """
    jobs = []
    try:
        req = urllib.request.Request(
            url, 
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) MKMD-Systems-Agent/2.0"}
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            xml_data = resp.read()
            if not xml_data.strip():
                return jobs
            
            tree = ET.fromstring(xml_data)
            for item in tree.findall("./channel/item"):
                title = item.findtext("title", "").strip()
                link = item.findtext("link", "").strip()
                desc = item.findtext("description", "").strip()
                guid = item.findtext("guid", link).strip()
                
                # Sanitize HTML tags out of job descriptions safely
                clean_desc = re.sub(r"<[^>]+>", " ", desc)
                
                if ":" in title:
                    parts = title.split(":", 1)
                    company = parts[0].strip()
                    role = parts[1].strip()
                else:
                    company = "Niche Inefficient Principal"
                    role = title

                jobs.append({
                    "raw_id": guid,
                    "company": company,
                    "role": role,
                    "description": clean_desc.strip()[:4000],
                    "url": link,
                    "sector_hint": sector_name
                })
    except Exception as e:
        print(f"[INGESTION BYPASS] Skipping feed pipeline for {sector_name}: {e}")
    return jobs

def fetch_inbound_webhook_alerts() -> list:
    """
    Consumes raw alert files pushed from Make.com into inbound_alerts/.
    Supports both raw plain-text email dumps and structured JSON payloads.
    """
    jobs = []
    search_paths = list((REPO_ROOT / "inbound_alerts").glob("alert_*")) + list(REPO_ROOT.glob("alert_*"))

    for alert_file in search_paths:

        try:
            raw_content = alert_file.read_text(encoding="utf-8").strip()
            if not raw_content:
                alert_file.unlink()
                continue

            # Try structured JSON first; fall back to raw plain-text email dump
            if raw_content.startswith("{"):
                try:
                    data = json.loads(raw_content, strict=False)
                except json.JSONDecodeError:
                    data = {"text": raw_content}
            else:
                data = {"text": raw_content}

            body_text = data.get("body") or data.get("text") or raw_content
            first_line = body_text.splitlines()[0] if body_text.splitlines() else alert_file.stem

            jobs.append({
                "raw_id": str(data.get("id") or alert_file.stem).strip(),
                "company": str(data.get("company") or data.get("from") or "Inbound Alert Digest").strip(),
                "role": str(data.get("title") or data.get("subject") or first_line[:100]).strip(),
                "description": body_text[:4000],
                "url": str(data.get("link") or f"https://github.com{alert_file.name}").strip(),
                "sector_hint": str(data.get("sector") or "Maritime / Private Aviation / UHNWI").strip()
            })
            alert_file.unlink()
            print(f"[WEBHOOK CONSUMED] Safely integrated and cleaned alert payload: {alert_file.name}")
        except Exception as e:
            print(f"[WARN] Inbound alert structure processing error on file {alert_file.name}: {e}")
    return jobs
    
# --- DETERMINISTIC MEMORY REGISTER & STATE LIFECYCLE ---
def read_ledger() -> list:
    """Reads current tracking repository database file safely."""
    if not TRACKING_CSV.exists():
        return []
    rows = []
    with open(TRACKING_CSV, mode="r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for r in reader:
            rows.append(r)
    return rows

def execute_lifecycle_cleanup(rows: list) -> list:
    """
    Maintains clean dashboard boundaries. If an unapproved record hits the 7-day 
    expiration limit, it flips it to Expired instead of deleting the row.
    This protects historical state tracking and prevents duplicate entry logging.
    """
    cutoff_date = datetime.now() - timedelta(days=7)
    for r in rows:
        if r.get("Status_Tracking") == "Discovered":
            try:
                log_time = datetime.strptime(r["Date_Logged"], "%Y-%m-%d")
                if log_time < cutoff_date:
                    r["Status_Tracking"] = "Expired"
                    print(f"[STATE SHIFT] Stale item shifted to Expired status: {r['JOB_ID']} ({r['Company_Name']})")
            except Exception:
                pass
    return rows

def generate_deterministic_id(company: str, raw_link: str) -> str:
    """
    Creates a secure, permanent SHA-256 fingerprint for every job.
    Bypasses volatile runtime hashing, guaranteeing zero duplicate entries across runs.
    """
    clean_company = re.sub(r"[^\w]", "", company.replace(" ", "_")).upper()[:12]
    hasher = hashlib.sha256(raw_link.encode("utf-8")).hexdigest()[:6].upper()
    return f"JOB-{clean_company}-{hasher}"

# --- AI CORE INFERENCE & ADAPTIVE TAILORING AGENT ---
def evaluate_market_fit(job: dict, rag_context: dict) -> dict:
    """Routes target opportunity descriptions through the Gemini API context vault."""
    if not GEMINI_API_KEY:
        raise ValueError("CRITICAL SYSTEM FAILURE: GEMINI_API_KEY secret is not provisioned.")

    prompt = f"""
You are the elite Executive Systems Architect Agent working directly for Mueni Kitoko.
Mueni's Core Technical Capabilities & Matrix (STRICT COMPLIANCE REQUIRED - ZERO HALLUCINATION ALLOWED):
{rag_context['resume']}

Detailed Project Implementations & Drawer Stack Architecture:
{rag_context['portfolio']}

Target Vacancy Information Data Block:
- Issuing Entity: {job['company']}
- Stated Role: {job['role']}
- Market Sector Context: {job['sector_hint']}
- Description Payload:
\"\"\"{job['description']}\"\"\"

CRITICAL TARGET PARSING RULES:
1. If the payload is an email digest containing multiple jobs, select the SINGLE best technical/infrastructure/IT match (if none are technical/IT roles, score below 30).
2. Extract the exact hiring Company Name (or issuing organization) and exact clean Position Title.
3. Assign a deterministic fit SCORE from 0 to 100 based on her 10 projects.
4. Scan for laptop provisioning parameters. Mark field exactly as "Yes", "No", or "Not Specified".
5. Extract Target Market Sector (Must be ONE of: Maritime, Aviation, Family Office, Autonomous Startup).
6. Identify Target Platform architecture (e.g., AWS Cloud, K3s Hybrid Clustering, Bare-Metal Linux, Starlink/VSAT Networks).
7. State the clear business bottleneck or system friction this company needs resolved in exactly 1 or 2 clean sentences.
8. Generate a highly confident Strategic Pitch Angle explicitly matching her verified infrastructure metrics ($74k/yr waste reduction or $65k/yr data tracking recovery efficiency).
9. Extract the direct job application URL from the email text if present (otherwise return empty string "").

Output strictly valid raw JSON code output format containing these exact structural string keys:
{{
  "score": <integer>,
  "company_name": "string",
  "position_title": "string",
  "sector": "string",
  "platform": "string",
  "income_floor": "string",
  "hardware_required": "string",
  "problem_to_solve": "string",
  "strategic_pitch_angle": "string",
  "job_url": "string"
}}
"""
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"}
    }

    try:
        req = urllib.request.Request(
            GEMINI_ENDPOINT,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            response_payload = json.loads(resp.read().decode("utf-8"))
            raw_text = response_payload["candidates"][0]["content"]["parts"][0]["text"]
            return json.loads(raw_text)
    except urllib.error.HTTPError as e:
        err_details = e.read().decode("utf-8", errors="ignore")
        print(f"[ERROR] Gemini HTTP {e.code} for {job['company']}: {err_details[:300]}")
        return {
            "score": 0, "company_name": job["company"], "position_title": job["role"],
            "sector": "Maritime", "platform": "Multi-Cloud",
            "income_floor": "Market Rate", "hardware_required": "Not Specified",
            "problem_to_solve": f"Gemini HTTP {e.code} - check Actions log.",
            "strategic_pitch_angle": "Deploying zero-trust perimeter containment and edge workflow integrations.",
            "job_url": job["url"]
        }
    except Exception as e:
        print(f"[ERROR] Gemini inference parsing failed for {job['company']}: {e}")
        return {
            "score": 0, "company_name": job["company"], "position_title": job["role"],
            "sector": "Maritime", "platform": "Multi-Cloud",
            "income_floor": "Market Rate", "hardware_required": "Not Specified",
            "problem_to_solve": "Bypassed automatic linguistic extraction.",
            "strategic_pitch_angle": "Deploying zero-trust perimeter containment and edge workflow integrations.",
            "job_url": job["url"]
        } 

def assemble_application_package(job: dict, eval_metrics: dict, rag_context: dict) -> tuple:
    """Generates an assertive, metrics-dense application package (Cover Letter and Tailored Resume) mapped to her profile."""
    prompt = f"""
You are compiling a highly assertive application package on behalf of Mueni Kitoko.
Mueni's Structural Value Pitch:
"I build zero-trust, automated backup, and resilient cloud/edge security infrastructure for operations that cannot afford data leaks, operational friction, or downtime."

Universal Base Cover Letter Asset & Blueprint:
{rag_context['cover_letter_template']}

Master Resume Blueprint:
{rag_context['resume']}

Target Engagement Scope:
- Company Profile: {job['company']}
- Systems Title: {job['role']}
- Core System Friction: {eval_metrics['problem_to_solve']}
- Position Strategy Angle: {eval_metrics['strategic_pitch_angle']}

COMPLIANCE MANDATES:
- Maintain an authoritative, solution-first tone.
- Map the core operational problem directly into her relevant portfolio drawers.
- Maintain her verified system metrics ($74k/year cost savings or $65k automated disaster recovery optimizations).

Output a raw JSON block containing these two string keys:
{{
  "cover_letter": "An assertive cover letter swapping all placeholders securely.",
  "tailored_resume": "A customized version of her resume that highlights the specific GitHub projects from her portfolio index (out of her 10 projects) that directly address the company's tech stack and friction points."
}}
"""
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"}
    }
    try:
        req = urllib.request.Request(
            GEMINI_ENDPOINT,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            response_payload = json.loads(resp.read().decode("utf-8"))
            raw_text = response_payload["candidates"][0]["content"]["parts"][0]["text"]
            pkg = json.loads(raw_text)
            return pkg.get("cover_letter", ""), pkg.get("tailored_resume", "")
    except Exception as e:
        print(f"[ERROR] Failed drafting tailored package for {job['company']}: {e}")
        return "Draft generation timeout.", "Resume generation timeout."

# --- DATABASE PERSISTENCE LAYER ---
def write_ledger(rows: list):
    with open(TRACKING_CSV, mode="w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

# --- SYSTEM EXECUTION CORE LOOP ---
def main():
    print("[SYSTEM INITIALIZATION] Hydrating RAG context repositories...")
    rag_data = load_rag_context()
    ledger_records = read_ledger()
    
    # Run historical 7-day status cleanup shifts
    ledger_records = execute_lifecycle_cleanup(ledger_records)
    historical_registry_keys = {row["JOB_ID"] for row in ledger_records}

    print("[STREAM INGESTION] Crawling high-end target vectors...")
    
    # Intercept Private Custom Email Alert Pipelines (Track 1 Folder)
    stealth_webhook_alerts = fetch_inbound_webhook_alerts()
    
    opportunity_pool = stealth_webhook_alerts
    staged_new_records = []
    timestamp_today = datetime.now().strftime("%Y-%m-%d")

    for target_job in opportunity_pool:
        unique_job_id = generate_deterministic_id(target_job["company"], target_job["url"])
        
        # Enforce absolute deduplication guardrails
        if unique_job_id in historical_registry_keys:
            continue

        print(f"[EVALUATING FIT] {target_job['company']} -> {target_job['role']}")
        analysis_data = evaluate_market_fit(target_job, rag_data)
        time.sleep(4)  # Prevents Gemini API free-tier 429 rate-limit errors
        assigned_score = int(analysis_data.get("score", 0))

        # Apply Gemini-extracted clean company name & role title
        clean_company = analysis_data.get("company_name") or target_job["company"]
        clean_role = analysis_data.get("position_title") or target_job["role"]
        target_job["company"] = clean_company
        target_job["role"] = clean_role

        drafts_storage_reference = ""
        
        # --- 50% ABSOLUTE STRATEGIC MATCH GATE THRESHOLD ---
        if assigned_score >= 50:
            clean_folder_name = re.sub(r"[^\w\-]", "", target_job["company"].replace(" ", "_"))
            target_build_path = DRAFTS_DIR / f"{clean_folder_name}_{unique_job_id}"
            target_build_path.mkdir(parents=True, exist_ok=True)

            # Generate both custom cover letter and project-tailored resume strings simultaneously
            cl_text, resume_text = assemble_application_package(target_job, analysis_data, rag_data)
            
            # Save pre-written assets natively into your private repository drafts folder
            (target_build_path / "cover_letter.md").write_text(cl_text, encoding="utf-8")
            (target_build_path / "tailored_resume.md").write_text(resume_text, encoding="utf-8")

            # Save the clean reference path for your visual Airtable link column
            drafts_storage_reference = f"drafts/{clean_folder_name}_{unique_job_id}/"
            print(f"🎉 TARGET MATCH SECURED ({assigned_score}%): Application package compiled at {drafts_storage_reference}")

        new_row_payload = {
            "JOB_ID": unique_job_id,
            "Date_Logged": timestamp_today,
            "Target_Market_Sector": analysis_data.get("sector", target_job["sector_hint"]),
            "Target_Platform": analysis_data.get("platform", "Multi-Cloud Edge Stack"),
            "Company_Name": target_job["company"],
            "Position_Title": target_job["role"],
            "Offered_Income_Floor": analysis_data.get("income_floor", "$4,500+ Base Scale"),
            "Hardware_Laptop_Required": analysis_data.get("hardware_required", "Not Specified"),
            "Status_Tracking": "Discovered",
            "SCORE": assigned_score,
            "Problem to solve": analysis_data.get("problem_to_solve", "System bottleneck triage required."),
            "Strategic_Pitch_Angle": analysis_data.get("strategic_pitch_angle", "Positioned via portfolio metrics."),
            "Draft_Artifacts_Path": f"https://github.com/mkmd-systems1git/mkmd_application_assets/tree/main/{drafts_storage_reference}" if drafts_storage_reference else "",
            "URL": analysis_data.get("job_url") or target_job["url"]
        }

        staged_new_records.append(new_row_payload)
        historical_registry_keys.add(unique_job_id)

    # Commit records to the tracking ledger file
    write_ledger(ledger_records + staged_new_records)
    print(f"[PIPELINE TASK COMPLETE] Safely logged {len(staged_new_records)} fresh, unique matching opportunities.")

if __name__ == "__main__":
    main()
