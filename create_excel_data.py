"""
create_excel_data.py

Generates clinical_trials_data.xlsx — the single source of truth for all
seed data. The workbook has six sheets:

    Drugs | Trials | Sponsors | Researchers | Hospitals | Indications

db_setup.py reads this file to populate Neo4j.
Run standalone to (re)create the Excel file:
    python create_excel_data.py
"""

from openpyxl import Workbook
from openpyxl.styles import (
    Alignment, Border, Font, GradientFill, PatternFill, Side
)
from openpyxl.utils import get_column_letter

OUTPUT_PATH = "clinical_trials_data.xlsx"

# ── colour palette ────────────────────────────────────────────────────────────
HEADER_BG   = "1F4E79"   # dark blue
HEADER_FG   = "FFFFFF"   # white
ALT_ROW_BG  = "DCE6F1"   # light blue
BORDER_COL  = "BFBFBF"

# ── raw data ──────────────────────────────────────────────────────────────────

DRUGS = [
    ["Name","Generic Name","Mechanism","Therapeutic Area","Approval Status","Approval Year","Developer"],
    ["Keytruda","pembrolizumab","PD-1 inhibitor","Oncology","FDA Approved",2014,"Merck"],
    ["Opdivo","nivolumab","PD-1 inhibitor","Oncology","FDA Approved",2014,"Bristol-Myers Squibb"],
    ["Tecentriq","atezolizumab","PD-L1 inhibitor","Oncology","FDA Approved",2016,"Genentech"],
    ["Tagrisso","osimertinib","EGFR inhibitor","Oncology","FDA Approved",2015,"AstraZeneca"],
    ["Leqembi","lecanemab","Anti-amyloid antibody","Neurology","FDA Approved",2023,"Eisai/Biogen"],
    ["Donanemab","donanemab","Anti-amyloid antibody","Neurology","FDA Approved",2024,"Eli Lilly"],
    ["Entresto","sacubitril/valsartan","ARNi","Cardiology","FDA Approved",2015,"Novartis"],
    ["Farxiga","dapagliflozin","SGLT2 inhibitor","Cardiology","FDA Approved",2014,"AstraZeneca"],
    ["Alpha-101","alpha-101","CAR-T cell therapy","Oncology","Investigational","","BioTech Alpha"],
]

SPONSORS = [
    ["Name","Country","Type"],
    ["Pfizer","USA","Big Pharma"],
    ["Novartis","Switzerland","Big Pharma"],
    ["AstraZeneca","UK","Big Pharma"],
    ["BioTech Alpha","USA","Biotech"],
    ["Moderna","USA","Biotech"],
]

HOSPITALS = [
    ["Name","Location","Tier"],
    ["Mayo Clinic","Rochester, MN","Academic"],
    ["Johns Hopkins Hospital","Baltimore, MD","Academic"],
    ["Massachusetts General Hospital","Boston, MA","Academic"],
    ["Cedars-Sinai Medical Center","Los Angeles, CA","Academic"],
    ["Stanford Medical Center","Stanford, CA","Academic"],
]

RESEARCHERS = [
    ["Name","Specialty","H-Index"],
    ["Dr. Sarah Smith","Oncology",42],
    ["Dr. Raj Patel","Cardiology",38],
    ["Dr. Lisa Chen","Neurology",55],
    ["Dr. Marcus Jones","Immunology",31],
    ["Dr. Wei Wang","Oncology",47],
]

INDICATIONS = [
    ["Name","ICD-10","Category"],
    ["Non-Small Cell Lung Cancer","C34","Oncology"],
    ["Heart Failure","I50","Cardiology"],
    ["Alzheimer's Disease","G30","Neurology"],
    ["Rheumatoid Arthritis","M05","Immunology"],
    ["Melanoma","C43","Oncology"],
]

TRIALS = [
    # 23 columns
    ["Trial ID","Title","Drug Name","Phase","Status","Enrollment",
     "Start Year","End Year","Primary Endpoint","Outcome",
     "Overall Survival Months","Hazard Ratio","P-Value",
     "AE Grade3+ %","Indication","Sponsor","Hospital 1","Hospital 2",
     "Principal Investigator","Dosing","Competition Basis",
     "Competitor 1","Competitor 2"],
    ["NCT00001","Keytruda vs Chemotherapy in Advanced NSCLC","Keytruda",
     "Phase III","Completed",1274,2016,2019,"Overall Survival","Positive",
     26.3,0.63,0.0002,17.8,"Non-Small Cell Lung Cancer","Pfizer",
     "Mayo Clinic","Johns Hopkins Hospital","Dr. Sarah Smith","200mg Q3W",
     "PD-1/PD-L1 checkpoint inhibition","Opdivo","Tecentriq"],
    ["NCT00002","Opdivo + Ipilimumab in Metastatic NSCLC","Opdivo",
     "Phase III","Completed",1739,2016,2020,"Overall Survival","Positive",
     17.1,0.79,0.007,32.8,"Non-Small Cell Lung Cancer","Pfizer",
     "Massachusetts General Hospital","","Dr. Wei Wang","3mg/kg Q2W",
     "PD-1/PD-L1 checkpoint inhibition","Keytruda","Tecentriq"],
    ["NCT00003","Tagrisso in EGFR-Mutated NSCLC (FLAURA)","Tagrisso",
     "Phase III","Completed",556,2015,2019,"Progression-Free Survival","Positive",
     38.6,0.46,0.0001,10.0,"Non-Small Cell Lung Cancer","AstraZeneca",
     "Stanford Medical Center","","Dr. Sarah Smith","80mg QD",
     "EGFR-targeted therapy","",""],
    ["NCT00004","Leqembi in Early Alzheimer Disease (CLARITY AD)","Leqembi",
     "Phase III","Completed",1795,2019,2022,"CDR-SB Score","Positive",
     "","",0.00005,14.0,"Alzheimer's Disease","Novartis",
     "Mayo Clinic","","Dr. Lisa Chen","10mg/kg Q2W",
     "Anti-amyloid clearance","Donanemab",""],
    ["NCT00005","Donanemab in Early Symptomatic Alzheimer (TRAILBLAZER-ALZ 2)","Donanemab",
     "Phase III","Completed",1736,2020,2023,"iADRS Score","Positive",
     "","",0.0001,14.5,"Alzheimer's Disease","Pfizer",
     "Johns Hopkins Hospital","","Dr. Lisa Chen","700/1400mg Q4W",
     "Anti-amyloid clearance","Leqembi",""],
    ["NCT00006","Entresto in HFrEF (PARADIGM-HF)","Entresto",
     "Phase III","Completed",8442,2011,2014,"CV Death or HF Hospitalization","Positive",
     "","",0.8,5.6,"Heart Failure","Novartis",
     "Massachusetts General Hospital","","Dr. Raj Patel","97/103mg BID",
     "Heart failure mortality reduction","Farxiga",""],
    ["NCT00007","Farxiga in Heart Failure with Reduced EF (DAPA-HF)","Farxiga",
     "Phase III","Completed",4744,2017,2019,"Worsening HF or CV Death","Positive",
     "","",0.74,6.1,"Heart Failure","AstraZeneca",
     "Cedars-Sinai Medical Center","","Dr. Raj Patel","10mg QD",
     "Heart failure mortality reduction","Entresto",""],
    ["NCT00008","Alpha-101 CAR-T in Refractory Melanoma","Alpha-101",
     "Phase II","Active",120,2022,"","Objective Response Rate","Interim Positive",
     "","","",22.0,"Melanoma","BioTech Alpha",
     "Stanford Medical Center","","Dr. Marcus Jones","Single infusion",
     "CAR-T immunotherapy","",""],
    ["NCT00009","Tecentriq + Bevacizumab in NSCLC (IMpower150)","Tecentriq",
     "Phase III","Completed",1202,2015,2018,"Progression-Free Survival","Positive",
     19.2,0.78,0.02,58.0,"Non-Small Cell Lung Cancer","Pfizer",
     "Massachusetts General Hospital","","Dr. Wei Wang","1200mg Q3W",
     "PD-1/PD-L1 checkpoint inhibition","Keytruda","Opdivo"],
    ["NCT00010","Keytruda in Melanoma Adjuvant Setting (KEYNOTE-054)","Keytruda",
     "Phase III","Completed",1019,2015,2022,"Recurrence-Free Survival","Positive",
     "","",0.59,14.7,"Melanoma","Pfizer",
     "Mayo Clinic","","Dr. Sarah Smith","200mg Q3W",
     "PD-1 immunotherapy adjuvant","",""],
]

# ── helpers ───────────────────────────────────────────────────────────────────

def thin_border():
    s = Side(style="thin", color=BORDER_COL)
    return Border(left=s, right=s, top=s, bottom=s)

def header_font():
    return Font(name="Arial", bold=True, color=HEADER_FG, size=10)

def body_font():
    return Font(name="Arial", size=10)

def header_fill():
    return PatternFill("solid", fgColor=HEADER_BG)

def alt_fill():
    return PatternFill("solid", fgColor=ALT_ROW_BG)

def style_sheet(ws, data: list[list], col_widths: list[int]):
    for r_idx, row in enumerate(data, start=1):
        for c_idx, val in enumerate(row, start=1):
            cell = ws.cell(row=r_idx, column=c_idx, value=val)
            cell.font   = header_font() if r_idx == 1 else body_font()
            cell.fill   = header_fill() if r_idx == 1 else (alt_fill() if r_idx % 2 == 0 else PatternFill())
            cell.border = thin_border()
            cell.alignment = Alignment(wrap_text=True, vertical="top")

    # freeze header row
    ws.freeze_panes = ws["A2"]

    # auto-filter
    ws.auto_filter.ref = ws.dimensions

    # column widths
    for i, w in enumerate(col_widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w

    # row heights
    ws.row_dimensions[1].height = 20
    for r in range(2, ws.max_row + 1):
        ws.row_dimensions[r].height = 15


# ── build workbook ────────────────────────────────────────────────────────────

def create_excel():
    wb = Workbook()
    wb.remove(wb.active)   # remove default blank sheet

    # -- Drugs --
    ws_drugs = wb.create_sheet("Drugs")
    style_sheet(ws_drugs, DRUGS, [14,20,22,16,15,14,22])

    # -- Trials (main sheet) --
    ws_trials = wb.create_sheet("Trials")
    style_sheet(ws_trials, TRIALS,
                [12,38,14,10,12,10,10,10,24,18,16,12,10,12,24,14,28,28,22,14,26,14,14])

    # -- Sponsors --
    ws_sponsors = wb.create_sheet("Sponsors")
    style_sheet(ws_sponsors, SPONSORS, [18,14,14])

    # -- Hospitals --
    ws_hospitals = wb.create_sheet("Hospitals")
    style_sheet(ws_hospitals, HOSPITALS, [30,22,12])

    # -- Researchers --
    ws_researchers = wb.create_sheet("Researchers")
    style_sheet(ws_researchers, RESEARCHERS, [22,16,10])

    # -- Indications --
    ws_indications = wb.create_sheet("Indications")
    style_sheet(ws_indications, INDICATIONS, [30,10,14])

    wb.save(OUTPUT_PATH)
    print(f"Excel data source created: {OUTPUT_PATH}")
    return OUTPUT_PATH


if __name__ == "__main__":
    create_excel()
