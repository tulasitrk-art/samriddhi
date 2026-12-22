"""
Built-in fallback / mock JSON feed for the Samriddhi scheme sync worker.
Provides the 25 national core statutory schemes plus combinatorial State x Category x Sector
concessional credit schemes (5,050 total) when EXTERNAL_SCHEMES_API_URL is not configured.
"""

from typing import Any, Dict, List
from app.core.constants import CATEGORY_INCOME_CEILINGS, CORE_STATUTORY_SCHEMES

DEFAULT_SOURCE_URL = "https://samriddhi.mosje.gov.in/api/v1/schemes/statutory-feed"

STATES = [
    ("AP", "Andhra Pradesh", "APSCCFC", "Andhra Pradesh State SC Cooperative Finance Corporation"),
    ("TS", "Telangana", "TGSCFC", "Telangana State SC Cooperative Finance Corporation"),
    ("TN", "Tamil Nadu", "TAHDCO", "Tamil Nadu Adi Dravidar Housing & Development Corporation"),
    ("KA", "Karnataka", "Dr. BR Ambedkar", "Dr. B.R. Ambedkar Development Corporation"),
    ("KL", "Kerala", "KSDC", "Kerala State Development Corporation for SC & ST"),
    ("MH", "Maharashtra", "LASDC / Mahapreit", "Lokshahir Annabhau Sathe Development Corporation"),
    ("GJ", "Gujarat", "GSCDC", "Gujarat Scheduled Castes Development Corporation"),
    ("MP", "Madhya Pradesh", "MPSCDC", "Madhya Pradesh State SC Development Corporation"),
    ("CG", "Chhattisgarh", "CGSCDC", "Chhattisgarh Rajya Antyavasayi Sahakari Vikas Nigam"),
    ("RJ", "Rajasthan", "RSCDC", "Rajasthan SC & ST Finance and Development Cooperative Corp"),
    ("UP", "Uttar Pradesh", "UPSCDC", "Uttar Pradesh SC Finance & Development Corporation"),
    ("BR", "Bihar", "BSCDC", "Bihar State SC Cooperative Development Corporation"),
    ("JH", "Jharkhand", "JHSCDC", "Jharkhand State SC Cooperative Development Corporation"),
    ("WB", "West Bengal", "WBSCSTDFC", "West Bengal SC ST Development & Finance Corporation"),
    ("OR", "Odisha", "OSFDC", "Odisha Scheduled Castes and Scheduled Tribes Development Corp"),
    ("PB", "Punjab", "PSCFC", "Punjab Scheduled Castes Land Development & Finance Corp"),
    ("HR", "Haryana", "HSCDC", "Haryana Scheduled Castes Finance and Development Corporation"),
    ("HP", "Himachal Pradesh", "HPSCSTDC", "H.P. Scheduled Castes & Scheduled Tribes Development Corp"),
    ("UK", "Uttarakhand", "UKSCDC", "Uttarakhand Bahujan Kalyan Nigam"),
    ("DL", "Delhi NCR", "DSCSC", "Delhi SC/ST/OBC/Minorities/Handicapped Financial Corp"),
    ("AS", "Assam", "ASCDC", "Assam State Development Corporation for SC"),
    ("TR", "Tripura", "TSCDC", "Tripura Scheduled Castes Cooperative Development Corp"),
    ("MN", "Manipur", "MSCDC", "Manipur State Scheduled Castes Development Corp"),
    ("ML", "Meghalaya", "MSSCDC", "Meghalaya State SC Development Corporation"),
    ("NL", "Nagaland", "NSCDC", "Nagaland State SC Development Corporation"),
    ("MZ", "Mizoram", "MZSCDC", "Mizoram State SC Development Corporation"),
    ("AR", "Arunachal Pradesh", "ARSCDC", "Arunachal Pradesh SC Development Corporation"),
    ("SK", "Sikkim", "SSCDC", "Sikkim Scheduled Castes & Tribes Development Corp"),
    ("GA", "Goa", "GSCDC", "Goa State Scheduled Castes and Other Backward Classes Finance Corp"),
    ("PY", "Puducherry", "PSCDC", "Puducherry Adi Dravidar Development Corporation (PADCO)"),
    ("JK", "Jammu & Kashmir", "JKSCSTDFC", "J&K Scheduled Castes, Scheduled Tribes & Backward Classes Corp"),
    ("LA", "Ladakh", "LADCDC", "Ladakh Autonomous Hill Development Council Welfare"),
    ("CH", "Chandigarh", "CSCFC", "Chandigarh SC Financial and Development Corporation"),
    ("DN", "Dadra & Nagar Haveli", "DNHWelfare", "Dadra and Nagar Haveli Social Welfare Directorate"),
    ("DD", "Daman & Diu", "DDWelfare", "Daman and Diu Social Welfare Development Agency"),
    ("AN", "Andaman & Nicobar", "ANIWelfare", "Andaman & Nicobar Island Social Welfare Advisory Board"),
    ("LD", "Lakshadweep", "LDWelfare", "Lakshadweep Tribal & Backward Classes Welfare Agency"),
]

SECTORS = [
    ("MICRO", "Micro Credit", "🛒", 140000.0, 90.0, 10.0, 5.5, 6.5, 3, 3, "Small-scale micro credit and vending support"),
    ("MICRO_WOMEN", "Women Micro Finance", "👩‍💼", 200000.0, 95.0, 5.0, 4.5, 99.0, 3, 3, "Dedicated women entrepreneurship micro loan"),
    ("TERM", "Term Loan & Capital Assets", "🏢", 5000000.0, 90.0, 10.0, 6.0, 7.0, 6, 5, "Machinery, factory setup and capital asset finance"),
    ("EDU_DOMESTIC", "Domestic Higher Education", "🎓", 2000000.0, 90.0, 10.0, 4.5, 5.5, 6, 5, "Concessional education loan for professional degrees"),
    ("EDU_ABROAD", "Overseas Education", "✈️", 3000000.0, 90.0, 10.0, 5.0, 6.0, 6, 5, "Foreign postgraduate university education loan"),
    ("GREEN_ENERGY", "Green Business & Solar", "🌱", 3000000.0, 90.0, 10.0, 5.5, 6.5, 6, 5, "E-vehicles, rooftop solar and green polyhouse credit"),
    ("SANITATION", "Sanitation & Clean Tech", "🚛", 5000000.0, 90.0, 10.0, 5.0, 6.0, 6, 7, "Mechanized cleaning vehicles and sanitation machinery"),
    ("ARTISAN", "Handloom & Artisans", "🎨", 500000.0, 90.0, 10.0, 4.5, 5.5, 6, 3, "Weaving looms, handicraft toolkits and raw materials"),
    ("SMALL_BUSINESS", "Small Retail & Vending", "🔧", 1000000.0, 90.0, 10.0, 6.0, 7.0, 6, 4, "Repair workshop, grocery store, and retail shop credit"),
    ("AGRI_WOMEN", "Dairy & Agriculture", "🌾", 300000.0, 90.0, 10.0, 4.5, 5.5, 6, 3, "Milch cattle, dairy chilling units and organic farming"),
    ("HEALTHCARE_PWD", "Healthcare & Divyangjan Assistive", "♿", 1500000.0, 90.0, 10.0, 4.0, 4.5, 9, 6, "Accessible transport, rehabilitation clinic, and assistive devices"),
    ("EV_TRANSPORT", "Commercial E-Vehicle Transport", "🛺", 2500000.0, 90.0, 10.0, 5.5, 6.5, 6, 5, "Electric auto rickshaws, delivery vans and logistics finance"),
]

CASTES = [
    ("SC", "Scheduled Castes", 500000.0, "NSFDC"),
    ("ST", "Scheduled Tribes", 600000.0, "NSTFDC"),
    ("OBC", "Other Backward Classes", 800000.0, "NBCFDC"),
    ("OBC_NCL", "OBC Non-Creamy Layer", 800000.0, "NBCFDC"),
    ("OBC_CL", "OBC Creamy Layer", 1200000.0, "MSME"),
    ("EWS", "Economically Weaker Sections", 800000.0, "MoSJE"),
    ("GEN", "General / Open Category", 1200000.0, "PMEGP"),
    ("EBC", "Economically Backward Classes", 800000.0, "NBCFDC"),
    ("DNT", "De-notified Tribes", 600000.0, "DWBDNC"),
    ("NT", "Nomadic Tribes", 600000.0, "DWBDNC"),
    ("SNT", "Semi-Nomadic Tribes", 600000.0, "DWBDNC"),
    ("PWD", "Persons with Disabilities", 600000.0, "NHFDC"),
    ("MIN_MUS", "Minority (Muslim)", 600000.0, "NMDFC"),
    ("MIN_CHR", "Minority (Christian)", 600000.0, "NMDFC"),
    ("MIN_SIK", "Minority (Sikh)", 600000.0, "NMDFC"),
    ("MIN_BUD", "Minority (Buddhist)", 600000.0, "NMDFC"),
    ("MIN_JAI", "Minority (Jain)", 600000.0, "NMDFC"),
    ("MIN_PAR", "Minority (Parsi)", 600000.0, "NMDFC"),
]

CORE_ICON_MAP = {
    "NSFDC_MCF": "🛒",
    "NSFDC_MSY": "👩‍💼",
    "NSFDC_TL": "🏢",
    "NSFDC_ELS_D": "🎓",
    "NSFDC_ELS_O": "✈️",
    "NSFDC_GBS": "🌱",
    "NSFDC_LVY": "🔧",
    "NSFDC_SUY": "🚛",
    "NSFDC_SSY": "🎨",
    "NSFDC_MKY": "🌾",
    "NSTFDC_AMSY": "🏹",
    "NSTFDC_TL": "🏢",
    "NSTFDC_MICRO": "🛒",
    "NBCFDC_SWARNIMA": "🌾",
    "NBCFDC_SAKSHAM": "💼",
    "NBCFDC_SHILP": "🎨",
    "NHFDC_SWAVALAMBAN": "♿",
    "NHFDC_VISHESH": "♿",
    "NMDFC_VIRASAT": "🤝",
    "NMDFC_MAHILA_SAMRIDDHI": "👩‍💼",
    "NMDFC_TL": "🏢",
    "SEED_LIVELIHOOD": "⛺",
    "PMEGP_SUBSIDY": "🏛️",
    "PM_MUDRA_TARUN": "💳",
    "PM_SVANIDHI": "🛍️",
}


def get_mock_schemes_feed(limit: int = 5050) -> List[Dict[str, Any]]:
    """
    Returns the built-in statutory + state-level mock JSON feed for testing and fallback sync.
    """
    schemes: List[Dict[str, Any]] = []
    seen_codes = set()

    for code, core in CORE_STATUTORY_SCHEMES.items():
        target_caste = core.get("target_caste", "SC")
        income_cap = CATEGORY_INCOME_CEILINGS.get(target_caste, 500000.0)
        schemes.append(
            {
                "scheme_code": code,
                "title": core["scheme_name"],
                "state": core.get("state_code", "ALL"),
                "caste_category": target_caste,
                "sector": core["category"],
                "max_loan_amount": float(core["max_project_cost"]),
                "interest_rate": float(core["interest_rate_female"]),
                "interest_rate_male": float(core["interest_rate_male"]),
                "govt_share_percent": float(core["govt_share_percent"]),
                "beneficiary_margin_percent": float(core["beneficiary_margin_percent"]),
                "moratorium_months": int(core["moratorium_months"]),
                "max_tenure_years": int(core["max_tenure_years"]),
                "income_limit": float(income_cap),
                "apex_corp": core.get("apex_corp", "NSFDC"),
                "description": core.get("description", ""),
                "eligibility_criteria": f"{target_caste} Beneficiary, Annual Family Income ≤ ₹ {income_cap:,.0f}",
                "icon": CORE_ICON_MAP.get(code, "✨"),
                "source_url": f"{DEFAULT_SOURCE_URL}/{code}",
                "status": "active",
            }
        )
        seen_codes.add(code)
        if len(schemes) >= limit:
            return schemes

    scheme_counter = 1
    for st_code, st_name, sca_short, sca_full in STATES:
        for c_code, c_name, c_ceiling, c_apex in CASTES:
            for s_code, s_name, s_icon, max_c, g_share, m_pct, f_rate, m_rate, mor, ten, s_desc in SECTORS:
                sch_code = f"SCH_{st_code}_{c_code}_{s_code}_{scheme_counter:04d}"
                scheme_counter += 1
                if sch_code in seen_codes:
                    continue
                seen_codes.add(sch_code)

                female_int = round(f_rate, 2)
                male_int = round(m_rate, 2)
                if c_code in ("ST", "PWD", "DNT", "NT", "SNT"):
                    female_int = max(3.5, female_int - 0.5)
                    male_int = max(4.5, male_int - 0.5)

                schemes.append(
                    {
                        "scheme_code": sch_code,
                        "title": f"{st_name} {sca_short} {c_name} {s_name} Scheme",
                        "state": st_code,
                        "caste_category": c_code,
                        "sector": s_code,
                        "max_loan_amount": float(max_c),
                        "interest_rate": female_int,
                        "interest_rate_male": male_int,
                        "govt_share_percent": float(g_share),
                        "beneficiary_margin_percent": float(m_pct),
                        "moratorium_months": int(mor),
                        "max_tenure_years": int(ten),
                        "income_limit": float(c_ceiling),
                        "apex_corp": c_apex,
                        "description": (
                            f"Subsidized concessional finance for {s_desc.lower()} provided under "
                            f"{sca_full} in {st_name} for eligible {c_name} applicants."
                        ),
                        "eligibility_criteria": f"{c_name} resident of {st_name}, Annual Family Income ≤ ₹ {c_ceiling:,.0f}",
                        "icon": s_icon,
                        "source_url": f"{DEFAULT_SOURCE_URL}/{sch_code}",
                        "status": "active",
                    }
                )
                if len(schemes) >= limit:
                    return schemes

    return schemes
