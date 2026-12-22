-- SAMRIDDHI Concessional Loan Portal Database Schema (PostgreSQL 16 + PostGIS)
-- Dynamic Scheme Sync Architecture + Pan-India Multi-State Channel Partner Routing

CREATE EXTENSION IF NOT EXISTS postgis;

DO $$ BEGIN
    CREATE TYPE partner_tier AS ENUM ('SCA', 'PSB', 'RRB');
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

DO $$ BEGIN
    CREATE TYPE app_status AS ENUM ('SUBMITTED', 'DOCS_VERIFIED', 'ROUTED_TO_CHANNEL', 'FIELD_INSPECTED', 'SANCTIONED', 'DISBURSED', 'REJECTED');
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

-- 1. DYNAMIC STATUTORY & STATE CONCESSIONAL SCHEMES TABLE
CREATE TABLE IF NOT EXISTS schemes (
    id SERIAL PRIMARY KEY,
    scheme_code VARCHAR(64) UNIQUE NOT NULL,
    title VARCHAR(255) NOT NULL,
    state VARCHAR(16) NOT NULL DEFAULT 'ALL',
    caste_category VARCHAR(32) NOT NULL DEFAULT 'ALL',
    sector VARCHAR(64) NOT NULL DEFAULT 'MICRO',
    max_loan_amount NUMERIC(14, 2) NOT NULL DEFAULT 140000.00,
    interest_rate NUMERIC(5, 2) NOT NULL DEFAULT 5.50,
    income_limit NUMERIC(14, 2) NOT NULL DEFAULT 500000.00,
    source_url TEXT,
    source_hash VARCHAR(64) NOT NULL,
    status VARCHAR(16) NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'draft')),
    synced_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    interest_rate_male NUMERIC(5, 2) NOT NULL DEFAULT 6.50,
    govt_share_percent NUMERIC(5, 2) NOT NULL DEFAULT 90.00,
    beneficiary_margin_percent NUMERIC(5, 2) NOT NULL DEFAULT 10.00,
    moratorium_months INT NOT NULL DEFAULT 3,
    max_tenure_years INT NOT NULL DEFAULT 3,
    apex_corp VARCHAR(64),
    description TEXT,
    eligibility_criteria TEXT,
    icon VARCHAR(16) NOT NULL DEFAULT '✨'
);

-- B-Tree Indexes for high-speed filtering on Schemes Directory
CREATE INDEX IF NOT EXISTS idx_schemes_state ON schemes USING btree (state);
CREATE INDEX IF NOT EXISTS idx_schemes_caste_category ON schemes USING btree (caste_category);
CREATE INDEX IF NOT EXISTS idx_schemes_sector ON schemes USING btree (sector);
CREATE INDEX IF NOT EXISTS idx_schemes_income_limit ON schemes USING btree (income_limit);

-- Initial Statutory Seed Snapshot (full 5,050+ catalog synced via async worker / cron)
INSERT INTO schemes (
    scheme_code, title, state, caste_category, sector,
    max_loan_amount, interest_rate, income_limit,
    source_url, source_hash, status,
    interest_rate_male, govt_share_percent, beneficiary_margin_percent,
    moratorium_months, max_tenure_years, apex_corp,
    description, eligibility_criteria, icon
) VALUES
('NSFDC_MCF', 'Micro Credit Finance Scheme (MCF)', 'ALL', 'SC', 'MICRO', 140000.00, 5.50, 500000.00, 'https://samriddhi.mosje.gov.in/api/v1/schemes/statutory-feed/NSFDC_MCF', 'b356343fc52fbd9380ff3bde950a66cd6c569c10404b07e49a93f3775c84cfa0', 'active', 6.50, 90.00, 10.00, 3, 3, 'NSFDC', 'Small retail, vegetable vending, tea shop, artisan trade for SC beneficiaries.', 'SC Beneficiary, Annual Family Income ≤ ₹ 500,000', '🛒'),
('NSFDC_MSY', 'Mahila Samriddhi Yojana (MSY)', 'ALL', 'SC', 'MICRO_WOMEN', 140000.00, 5.00, 500000.00, 'https://samriddhi.mosje.gov.in/api/v1/schemes/statutory-feed/NSFDC_MSY', '5deec96cd87285f619a2a2d9e36f9e33291593d20400772b6632d09f545963f7', 'active', 99.00, 95.00, 5.00, 3, 3, 'NSFDC', 'Specialized concessional micro finance for SC women entrepreneurs and SHGs.', 'SC Beneficiary, Annual Family Income ≤ ₹ 500,000', '👩‍💼'),
('NSFDC_TL', 'Term Loan General Scheme', 'ALL', 'SC', 'TERM', 5000000.00, 7.00, 500000.00, 'https://samriddhi.mosje.gov.in/api/v1/schemes/statutory-feed/NSFDC_TL', '3e77cc14e4ae1916eed4f132260adcac0d05aff825ff7c7af1836e787e748055', 'active', 7.50, 90.00, 10.00, 6, 5, 'NSFDC', 'Medium capital for dairy farms, commercial transport, and small manufacturing.', 'SC Beneficiary, Annual Family Income ≤ ₹ 500,000', '🏢'),
('NSFDC_ELS_D', 'Educational Loan Scheme (Domestic)', 'ALL', 'SC', 'EDU_DOMESTIC', 2000000.00, 6.00, 500000.00, 'https://samriddhi.mosje.gov.in/api/v1/schemes/statutory-feed/NSFDC_ELS_D', '94c4d87c6ce296cd6698fb64cd2ae343a8a191ef28790636ae744980c89b1e48', 'active', 7.00, 90.00, 10.00, 12, 5, 'NSFDC', 'Professional & technical degrees in India (Engineering, Medical, Law).', 'SC Beneficiary, Annual Family Income ≤ ₹ 500,000', '🎓'),
('NSFDC_ELS_O', 'Educational Loan Scheme (Abroad)', 'ALL', 'SC', 'EDU_ABROAD', 5000000.00, 6.50, 500000.00, 'https://samriddhi.mosje.gov.in/api/v1/schemes/statutory-feed/NSFDC_ELS_O', '1ecbc1227ec87bb53eed88a483b76a0ae00a9e1e76a3fbe58fbdeba0494d0395', 'active', 7.50, 90.00, 10.00, 12, 7, 'NSFDC', 'Higher studies in accredited foreign universities.', 'SC Beneficiary, Annual Family Income ≤ ₹ 500,000', '✈️'),
('NSFDC_GBS', 'Green Business Scheme', 'ALL', 'SC', 'GREEN_ENERGY', 3000000.00, 6.50, 500000.00, 'https://samriddhi.mosje.gov.in/api/v1/schemes/statutory-feed/NSFDC_GBS', '8409eb49b1439bbfe80df690fcbe485edd00f510fea0061a87e9f2072c756b8b', 'active', 7.00, 90.00, 10.00, 6, 5, 'NSFDC', 'Financing for battery e-Rickshaws, solar polyhouse, and eco-friendly machinery.', 'SC Beneficiary, Annual Family Income ≤ ₹ 500,000', '🌱'),
('NSFDC_LVY', 'Laghu Vyavsay Yojana', 'ALL', 'SC', 'SMALL_BUSINESS', 500000.00, 6.50, 500000.00, 'https://samriddhi.mosje.gov.in/api/v1/schemes/statutory-feed/NSFDC_LVY', '8d3321efd45f29361405d760fdf9018208d4c5f603dd21ddb74ead01d024edd1', 'active', 7.00, 90.00, 10.00, 6, 4, 'NSFDC', 'Rural workshops, tailoring centers, and repair centers.', 'SC Beneficiary, Annual Family Income ≤ ₹ 500,000', '🔧'),
('NSFDC_SUY', 'Swachhta Udyami Yojana', 'ALL', 'SC', 'SANITATION', 5000000.00, 5.50, 500000.00, 'https://samriddhi.mosje.gov.in/api/v1/schemes/statutory-feed/NSFDC_SUY', 'd0ff48e02962b49ec28e93a7c9532740a0d9befb05f8c5f8d7ffa82f87a0b7bb', 'active', 6.00, 90.00, 10.00, 6, 7, 'NSFDC', 'Mechanized cleaning machinery and sanitation transport vehicles for safai karamcharis.', 'SC Beneficiary, Annual Family Income ≤ ₹ 500,000', '🚛'),
('NSFDC_SSY', 'Shilpi Samriddhi Yojana', 'ALL', 'SC', 'ARTISAN', 140000.00, 5.00, 500000.00, 'https://samriddhi.mosje.gov.in/api/v1/schemes/statutory-feed/NSFDC_SSY', '78669ea141672a4fc90be2ebcaf2d7a999d07817c78b0caba0dfc832917b3e9e', 'active', 6.00, 90.00, 10.00, 3, 3, 'NSFDC', 'Handloom, terracotta, metal craft, and traditional SC artisans.', 'SC Beneficiary, Annual Family Income ≤ ₹ 500,000', '🎨'),
('NSFDC_MKY', 'Mahila Kisan Yojana', 'ALL', 'SC', 'AGRI_WOMEN', 140000.00, 5.00, 500000.00, 'https://samriddhi.mosje.gov.in/api/v1/schemes/statutory-feed/NSFDC_MKY', 'ae0ddb3915bc137fd897a8a6cae93e068a049e4d6cfff3f735e5a503dcb927f2', 'active', 99.00, 90.00, 10.00, 3, 3, 'NSFDC', 'Agriculture, goat rearing, floriculture exclusively for SC women farmers.', 'SC Beneficiary, Annual Family Income ≤ ₹ 500,000', '🌾'),
('NSTFDC_AMSY', 'Adivasi Mahila Sashaktikaran Yojana (AMSY)', 'ALL', 'ST', 'MICRO_WOMEN', 200000.00, 4.00, 600000.00, 'https://samriddhi.mosje.gov.in/api/v1/schemes/statutory-feed/NSTFDC_AMSY', '8ff6f8d4ccd0478eb73e7cf7f5d4a826dd8a9c075772b885822370ac707a58f3', 'active', 99.00, 90.00, 10.00, 6, 5, 'NSTFDC', 'Highly concessional credit of up to ₹2.00 Lakh at 4% interest exclusively for Scheduled Tribe women.', 'ST Beneficiary, Annual Family Income ≤ ₹ 600,000', '🏹'),
('NSTFDC_TL', 'NSTFDC Term Loan Scheme for ST Beneficiaries', 'ALL', 'ST', 'TERM', 5000000.00, 5.00, 600000.00, 'https://samriddhi.mosje.gov.in/api/v1/schemes/statutory-feed/NSTFDC_TL', '69bef0b1b2270cb9a182f5c081cbcb5f8e4155a7d7530578ac0e44a06f9d8fde', 'active', 6.00, 90.00, 10.00, 6, 7, 'NSTFDC', 'Term loan for viable income-generating projects in agriculture, agro-processing, and transport for ST individuals.', 'ST Beneficiary, Annual Family Income ≤ ₹ 600,000', '🏢'),
('NSTFDC_MICRO', 'NSTFDC Micro-Credit Scheme for Tribal SHGs', 'ALL', 'ST', 'MICRO', 500000.00, 5.00, 600000.00, 'https://samriddhi.mosje.gov.in/api/v1/schemes/statutory-feed/NSTFDC_MICRO', 'df4c98f18a0f76b7a2e724559e75f38e76429c43b046fb08b985fa15685cf368', 'active', 6.00, 90.00, 10.00, 3, 3, 'NSTFDC', 'Micro-finance for small business, minor forest produce trade, and handicraft SHGs for ST members.', 'ST Beneficiary, Annual Family Income ≤ ₹ 600,000', '🛒'),
('NBCFDC_SWARNIMA', 'New Swarnima Special Scheme for OBC / OBC-NCL Women', 'ALL', 'OBC_NCL', 'MICRO_WOMEN', 200000.00, 5.00, 800000.00, 'https://samriddhi.mosje.gov.in/api/v1/schemes/statutory-feed/NBCFDC_SWARNIMA', 'eed94d21894654e3b806c053633a7bcf43da1a2af66a842cc3c3cc79ec3baf66', 'active', 99.00, 95.00, 5.00, 6, 5, 'NBCFDC', 'Financial assistance to women belonging to OBC/OBC-NCL categories living below double poverty line.', 'OBC_NCL Beneficiary, Annual Family Income ≤ ₹ 800,000', '🌾'),
('NBCFDC_SAKSHAM', 'NBCFDC Saksham Scheme for Young Professionals (OBC / EBC)', 'ALL', 'OBC', 'SMALL_BUSINESS', 1500000.00, 5.50, 800000.00, 'https://samriddhi.mosje.gov.in/api/v1/schemes/statutory-feed/NBCFDC_SAKSHAM', 'c65a5ec0f4d3d0c38f00d4a6226338cff5d1abb6372564d84df121ba11abe015', 'active', 6.50, 90.00, 10.00, 6, 5, 'NBCFDC', 'Business establishment finance for OBC/EBC graduates and certified professionals.', 'OBC Beneficiary, Annual Family Income ≤ ₹ 800,000', '💼'),
('NBCFDC_SHILP', 'Shilp Sampada Artisanal Finance Scheme (OBC / EBC)', 'ALL', 'OBC_NCL', 'ARTISAN', 1000000.00, 5.00, 800000.00, 'https://samriddhi.mosje.gov.in/api/v1/schemes/statutory-feed/NBCFDC_SHILP', '1d55ac72cb7668d75bb54223845f08d21602e971193eb4a885a71b0ab640575a', 'active', 6.00, 90.00, 10.00, 6, 5, 'NBCFDC', 'Upgrading technical skills and credit for traditional OBC/EBC artisan clusters.', 'OBC_NCL Beneficiary, Annual Family Income ≤ ₹ 800,000', '🎨'),
('NHFDC_SWAVALAMBAN', 'Divyangjan Swavalamban Yojana (PwD Concessional Credit)', 'ALL', 'PWD', 'TERM', 5000000.00, 4.50, 600000.00, 'https://samriddhi.mosje.gov.in/api/v1/schemes/statutory-feed/NHFDC_SWAVALAMBAN', '8fee2c2277728ebe2d5dc3404dd5002a5326a40c90b3bc9ce2cb8bd4edf2ca54', 'active', 5.00, 90.00, 10.00, 9, 7, 'NHFDC', 'Concessional credit for self-employment, service units, and transport for persons with 40%+ benchmark disability.', 'PWD Beneficiary, Annual Family Income ≤ ₹ 600,000', '♿'),
('NHFDC_VISHESH', 'NHFDC Vishesh Microcredit Scheme for Divyangjan', 'ALL', 'PWD', 'MICRO', 100000.00, 4.00, 600000.00, 'https://samriddhi.mosje.gov.in/api/v1/schemes/statutory-feed/NHFDC_VISHESH', 'ca29110cc8515e04b993c9c87413d63c16825ccb5b61e552164250ef6460787e', 'active', 4.50, 95.00, 5.00, 3, 3, 'NHFDC', 'Direct micro-finance for small kiosks, vending, and digital service points for PwD beneficiaries.', 'PWD Beneficiary, Annual Family Income ≤ ₹ 600,000', '♿'),
('NMDFC_VIRASAT', 'Virasat Scheme for Minority Artisans & Craftspersons', 'ALL', 'MIN_MUS', 'ARTISAN', 1000000.00, 4.00, 600000.00, 'https://samriddhi.mosje.gov.in/api/v1/schemes/statutory-feed/NMDFC_VIRASAT', '1af1a143c4ffc5e79f8f7ddf494b14b1a94541f938d7ce0b2def58bcec4f6307', 'active', 5.00, 90.00, 10.00, 6, 5, 'NMDFC', 'Concessional credit for artisans from notified minority communities (Muslim, Christian, Sikh, Buddhist, Jain, Parsi).', 'MIN_MUS Beneficiary, Annual Family Income ≤ ₹ 600,000', '🤝'),
('NMDFC_MAHILA_SAMRIDDHI', 'Mahila Samriddhi Yojana for Minority Women', 'ALL', 'MIN_MUS', 'MICRO_WOMEN', 140000.00, 4.50, 600000.00, 'https://samriddhi.mosje.gov.in/api/v1/schemes/statutory-feed/NMDFC_MAHILA_SAMRIDDHI', '75c81a3ca140f430971dadf24661c7d893b8d9c515a97035ba5c45a2d3eb7b85', 'active', 99.00, 95.00, 5.00, 3, 3, 'NMDFC', 'Micro-finance linked with skill training for female members of notified minority communities.', 'MIN_MUS Beneficiary, Annual Family Income ≤ ₹ 600,000', '👩‍💼'),
('NMDFC_TL', 'NMDFC Term Loan General Scheme for Minorities', 'ALL', 'MIN_MUS', 'TERM', 3000000.00, 5.50, 600000.00, 'https://samriddhi.mosje.gov.in/api/v1/schemes/statutory-feed/NMDFC_TL', '0dd9eba263c7dccc29eaca0cc4dcdb58d8cd49c4d38180e60bc292e324803803', 'active', 6.00, 90.00, 10.00, 6, 5, 'NMDFC', 'Individual term loans for commercial ventures, agro-allied, and transport for minority beneficiaries.', 'MIN_MUS Beneficiary, Annual Family Income ≤ ₹ 600,000', '🏢'),
('SEED_LIVELIHOOD', 'SEED Scheme for Economic Empowerment of DNT / NT / SNT', 'ALL', 'DNT', 'SMALL_BUSINESS', 500000.00, 4.00, 500000.00, 'https://samriddhi.mosje.gov.in/api/v1/schemes/statutory-feed/SEED_LIVELIHOOD', '5787ed8e09f0a95f5f8cc18163a73e939470e329ac360c5e03c7a96bf82dc834', 'active', 5.00, 95.00, 5.00, 6, 5, 'DWBDNC', 'Central SEED welfare financing for De-notified, Nomadic, and Semi-Nomadic communities.', 'DNT Beneficiary, Annual Family Income ≤ ₹ 500,000', '⛺'),
('PMEGP_SUBSIDY', 'Prime Minister''s Employment Generation Programme (PMEGP)', 'ALL', 'GEN', 'TERM', 5000000.00, 6.50, 1200000.00, 'https://samriddhi.mosje.gov.in/api/v1/schemes/statutory-feed/PMEGP_SUBSIDY', 'e60b951f603446c3f441f993d2eb6bdde3eb875ef925fc6e8fa82469ca432b85', 'active', 7.00, 90.00, 10.00, 6, 7, 'KVIC / MSME', 'Credit-linked subsidy program with up to 25% (urban) to 35% (rural/special category) government margin subsidy.', 'GEN Beneficiary, Annual Family Income ≤ ₹ 1,200,000', '🏛️'),
('PM_MUDRA_TARUN', 'Pradhan Mantri MUDRA Yojana (Tarun / Kishore Category)', 'ALL', 'GEN', 'SMALL_BUSINESS', 1000000.00, 7.00, 1200000.00, 'https://samriddhi.mosje.gov.in/api/v1/schemes/statutory-feed/PM_MUDRA_TARUN', '48d0e164fdbff77d74a13548d72baab8b31db0d7ec8a305c2d80e299e27eb7c4', 'active', 7.50, 85.00, 15.00, 3, 5, 'MUDRA / SIDBI', 'Collateral-free institutional credit up to ₹10.00 Lakh for micro and small non-farm enterprises.', 'GEN Beneficiary, Annual Family Income ≤ ₹ 1,200,000', '💳'),
('PM_SVANIDHI', 'PM Street Vendor''s AtmaNirbhar Nidhi (PM SVANidhi)', 'ALL', 'EWS', 'MICRO', 50000.00, 7.00, 800000.00, 'https://samriddhi.mosje.gov.in/api/v1/schemes/statutory-feed/PM_SVANIDHI', '183ada43c1f9f7e655468c09ff2f1fb2cb72189117c036a56578534e1ee98427', 'active', 7.00, 100.00, 0.00, 1, 2, 'MoHUA / SIDBI', 'Working capital loan with 7% interest subsidy for urban street vendors and micro traders.', 'EWS Beneficiary, Annual Family Income ≤ ₹ 800,000', '🛍️')
ON CONFLICT (scheme_code) DO NOTHING;

-- 2. CHANNEL PARTNERS ACROSS INDIAN STATES
CREATE TABLE IF NOT EXISTS channel_partners (
    partner_id SERIAL PRIMARY KEY,
    state_code VARCHAR(8) NOT NULL,
    state_name VARCHAR(128) NOT NULL,
    partner_name VARCHAR(255) NOT NULL,
    partner_type partner_tier NOT NULL,
    branch_name VARCHAR(255) NOT NULL,
    location GEOMETRY(Point, 4326) NOT NULL,
    allocated_quota NUMERIC(14, 2) NOT NULL,
    utilized_quota NUMERIC(14, 2) NOT NULL,
    npa_percentage NUMERIC(5, 2) NOT NULL,
    officer_name VARCHAR(128) NOT NULL,
    officer_phone VARCHAR(32) NOT NULL,
    is_active BOOLEAN DEFAULT TRUE
);

CREATE INDEX IF NOT EXISTS idx_cp_geo ON channel_partners USING GIST(location);

-- SEED MULTI-STATE REPRESENTATIVE BRANCHES
TRUNCATE TABLE channel_partners CASCADE;
INSERT INTO channel_partners (state_code, state_name, partner_name, partner_type, branch_name, location, allocated_quota, utilized_quota, npa_percentage, officer_name, officer_phone) VALUES
-- Andhra Pradesh
('AP', 'Andhra Pradesh', 'AP State SC Co-op Finance Corp', 'SCA', 'District Office Kakinada', ST_SetSRID(ST_MakePoint(82.2420, 16.9950), 4326), 5000000.00, 1200000.00, 2.10, 'K. Rama Rao', '+91 88423 45671'),
('AP', 'Andhra Pradesh', 'State Bank of India', 'PSB', 'Kakinada Main Branch', ST_SetSRID(ST_MakePoint(82.2380, 16.9820), 4326), 10000000.00, 4500000.00, 4.30, 'P. Satyanarayana', '+91 88423 78901'),
('AP', 'Andhra Pradesh', 'Chaitanya Godavari Grameena Bank', 'RRB', 'Kakinada Rural Branch', ST_SetSRID(ST_MakePoint(82.2290, 16.9750), 4326), 3000000.00, 800000.00, 1.80, 'M. Srinivas', '+91 88423 11223'),
-- Telangana
('TS', 'Telangana', 'Telangana SC Co-operative Dev Corp', 'SCA', 'Masab Tank Head Office Hyderabad', ST_SetSRID(ST_MakePoint(78.4480, 17.3990), 4326), 8000000.00, 2000000.00, 1.90, 'T. Balakrishna', '+91 40234 56789'),
('TS', 'Telangana', 'State Bank of India', 'PSB', 'Gunfoundry Hyderabad', ST_SetSRID(ST_MakePoint(78.4790, 17.3910), 4326), 15000000.00, 5000000.00, 3.80, 'G. Madhusudhan', '+91 40234 11223'),
('TS', 'Telangana', 'Telangana Grameena Bank', 'RRB', 'Secunderabad Head Branch', ST_SetSRID(ST_MakePoint(78.4980, 17.4420), 4326), 4000000.00, 1200000.00, 2.40, 'D. Laxman', '+91 40234 44556'),
-- Maharashtra
('MH', 'Maharashtra', 'Mahatma Phule BC Development Corp', 'SCA', 'Nariman Point Mumbai', ST_SetSRID(ST_MakePoint(72.8258, 18.9256), 4326), 12000000.00, 3500000.00, 2.80, 'S. S. Patil', '+91 22220 12345'),
('MH', 'Maharashtra', 'Bank of Maharashtra', 'PSB', 'Shivajinagar Pune Branch', ST_SetSRID(ST_MakePoint(73.8567, 18.5204), 4326), 9000000.00, 2200000.00, 3.10, 'A. Deshmukh', '+91 20255 33445'),
-- Karnataka
('KA', 'Karnataka', 'Dr. B.R. Ambedkar Dev Corp', 'SCA', 'Vasanth Nagar Bengaluru', ST_SetSRID(ST_MakePoint(77.5946, 12.9716), 4326), 11000000.00, 4000000.00, 2.30, 'R. K. Siddarama', '+91 80222 99881'),
('KA', 'Karnataka', 'Karnataka Vikas Grameena Bank', 'RRB', 'Dharwad Branch', ST_SetSRID(ST_MakePoint(75.0078, 15.4589), 4326), 5000000.00, 1100000.00, 1.90, 'H. Gowda', '+91 83624 55667'),
-- Tamil Nadu
('TN', 'Tamil Nadu', 'TAHDCO Head Office', 'SCA', 'Nungambakkam Chennai', ST_SetSRID(ST_MakePoint(80.2410, 13.0604), 4326), 14000000.00, 3800000.00, 2.00, 'K. Annamalai', '+91 44282 77665'),
-- Uttar Pradesh
('UP', 'Uttar Pradesh', 'UP SC Finance & Dev Corp', 'SCA', 'Hazratganj Lucknow', ST_SetSRID(ST_MakePoint(80.9462, 26.8467), 4326), 20000000.00, 6000000.00, 3.40, 'R. N. Singh', '+91 52222 88990'),
-- Delhi NCR
('DL', 'Delhi', 'Delhi SC/ST/OBC Corp (DSFDC)', 'SCA', 'Ambedkar Bhawan New Delhi', ST_SetSRID(ST_MakePoint(77.2167, 28.6448), 4326), 8000000.00, 2500000.00, 1.70, 'M. K. Verma', '+91 11233 44556');

-- 3. APPLICATIONS TABLE
CREATE TABLE IF NOT EXISTS applications (
    application_id VARCHAR(64) PRIMARY KEY,
    applicant_name VARCHAR(128) NOT NULL,
    phone_number VARCHAR(16) NOT NULL,
    gender VARCHAR(16) NOT NULL,
    state_code VARCHAR(8) NOT NULL,
    district VARCHAR(64) NOT NULL,
    annual_income NUMERIC(12, 2) NOT NULL,
    project_cost NUMERIC(14, 2) NOT NULL,
    scheme_id VARCHAR(64) REFERENCES schemes(scheme_code),
    routed_partner_id INT REFERENCES channel_partners(partner_id),
    status app_status DEFAULT 'SUBMITTED',
    ocr_verified BOOLEAN DEFAULT FALSE,
    certificate_id VARCHAR(64),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);
