# Compliance docs roadmap (Microsoft Learn → markdown)

Which Microsoft Learn doc sets to convert next for the compliance knowledge base, after
Microsoft Purview. Converted pages go to Google Drive, never into git (see `README.md`),
using the converter in `tools/html2md` (see `web-to-markdown-converter.md`).

Source: the product list at <https://learn.microsoft.com/en-us/docs/>. Page counts are
entries in each doc set's table of contents, measured 2026-12-14. Some entries point into
other doc sets, so skip pages already converted when running one.

## Priorities

1. **US healthcare** first.
2. **US financial services** second.
3. US only for now; other regions (EU, ANZ, etc.) later.

Within each focus, work through the tiers in order and take the subsections that matter to
that industry.

Run order after Tier 4 (chosen 2026-12-14): Microsoft for Healthcare, then Defender XDR and
Defender for Office 365, then US financial services.

## Done

| Doc set | Pages | Optimized (L2) |
|---|---|---|
| Microsoft Purview: every section of its table of contents | 1,366 | 2026-12-17 |
| Purview troubleshooting (`/troubleshoot/microsoft-365/purview/`) | 57 | 2026-12-17 |
| US healthcare batch 1: HIPAA/HITECH, HITRUST, FDA 21 CFR Part 11, GxP, NIST CSF, SOC 2, ISO 27001, offerings overview, and all of service assurance (72) | 80 | 2026-12-17 |
| Tier 2, AI governance: Microsoft 365 Copilot hub (135), Microsoft Agent 365 (126), and 16 pages in other doc sets that its table of contents links to (Foundry, Defender XDR, Entra, Microsoft 365 admin, Purview, service descriptions); code samples and SDK references left out | 277 | 2026-12-17 |
| Tier 3, where Purview policies are enforced: Exchange Online security and compliance + mail flow rules (39), SharePoint/OneDrive compliance, sharing, access control, Advanced Management and version history (89), Teams security, compliance and privacy (39) + healthcare and US government guidance (9), Microsoft 365 Data Residency (42), Fabric governance (55), Power Platform security (101); Teams education, retail, frontline and nonprofit pages left out | 374 | 2026-12-17 |
| Tier 4A, identity and device access controls: Entra ID Governance (190, including a few linked pages on app provisioning, MFA and agent identities), Entra Conditional Access (83), Intune compliance and Conditional Access (28) | 301 | 2026-12-17 |
| Tier 4B, cloud app and cloud resource controls: Defender for Cloud Apps (168; the 38 REST API reference pages were left out here and done later, see Security operations), Azure Policy (84, including 2 linked pages on Storage minimum TLS and WAF policy), Defender for Cloud posture management (74) | 325 | 2026-12-17 |
| Tier 4C, Intune "Secure devices and data" (the rest of the section after the 28 Compliance and Conditional Access pages done in Tier 4A): endpoint security policies and settings references, security baselines, Defender for Endpoint integration, mobile threat defense partners, Microsoft Tunnel, LAPS, Endpoint Privilege Management, certificates and Cloud PKI | 145 | 2026-12-17 |
| Microsoft for Healthcare (`/industry/healthcare/`): Dynamics 365 and Power Platform solutions, Fabric healthcare data solutions, Teams integration, compliance and security overviews, reference architectures | 123 | 2026-12-17 |
| Security operations: Defender XDR (351 new; 6 of its 357 TOC pages were already converted) and Defender for Office 365 (194); one XDR URL redirected to a page already in the batch | 544 | 2026-12-17 |
| US financial services: regulatory offerings (7: 23 NYCRR Part 500, FFIEC, GLBA, SEC 17a-4/18a-6/FINRA 4511/CFTC 1.31 on one page, SOX, PCI DSS, KY3P) and Microsoft for Financial Services (`/industry/financial-services/`, 30: cloud platform, compliance, guidance, reference architectures) | 37 | 2026-12-17 |
| Tier 1 remainder (US and global): US Government offerings (CJIS, DFARS, DoD IL2/IL5, EAR, FedRAMP, FIPS 140-2, IRS 1075, ITAR, NIST 800-171, Section 508; 11), global offerings (CIS, CSA STAR, CyberGRX, ISO 22301/27017/27018/27701/42001, SOC 1/3, WCAG; 11), FERPA (1), `/compliance/us-government/` (3), Priva (11). GDPR, regional offerings, DORA and ANZ (deferred as non-US) were done later; see the Tier 1 non-US row | 37 | 2026-12-17 |
| Security operations: Microsoft Sentinel (396 pages from 398 TOC URLs; two redirected to pages already in the batch). Partner/ISV "Build and publish solutions" pages left out; Azure Storage Blob connector pages and the Reference section (ASIM included) kept | 396 | 2026-12-17 |
| Security operations: Microsoft Defender for Endpoint (576 pages from 577 TOC URLs; contact-support redirects to a Defender XDR page already converted). Links to other products in the TOC left out; API reference (136 pages) kept | 576 | 2026-12-17 |
| Security operations: Microsoft Defender for Identity (the whole TOC, 82 pages; all under `/defender-for-identity/`) | 82 | 2026-12-17 |
| Security operations: Microsoft Defender for Cloud, remaining sections (388 pages from 393 TOC URLs; 4 redirect to pages in the batch, 1 (update-regulatory-compliance-packages) to a Tier 4B page). Deploy and configure, workload protection, DevOps, investigation and response, integrations, and References kept | 388 | 2026-12-17 |
| Security operations: Microsoft Defender Vulnerability Management (the whole TOC, 38) and the 38 Defender for Cloud Apps REST API reference pages left out of Tier 4B (77 URLs; `working-with-cloud-discovery-data` redirects to a Tier 4B page and was set aside) | 76 | 2026-12-17 |
| Tier 1 non-US (deferred items): GDPR (31), 30 non-US regional offerings from `/compliance/regulatory/` (EU, UK, Germany, France incl. HDS, Netherlands incl. NEN-7510, Spain, Switzerland, Nordics, Poland, Belgium, Canada, Japan, Singapore, India, Australia, New Zealand, Argentina, Russia), ANZ (`/compliance/anz/`, 57: PSPF Purview guide, Essential Eight, ASD blueprints, NZISM) and DORA (3). Tier 1 is now complete | 121 | 2026-12-17 |
| Tier 5A: Entra Privileged Identity Management (45), ID Protection (27), monitoring and health (82) | 153 | 2026-12-17 |

"Optimized (L2)" is the date the batch's pages went through `html2md.optimize` (see
`optimized-markdown-plan.md`). The L2 corpus is in Drive under `web-to-markdown-optimized`:
5,454 enriched pages (3 duplicate ids that appear in two batches were kept once), 41,176
chunks, and the manifest, links file and report. From Tier 5B on, run the optimizer right
after conversion and QA, and rerun local links across the whole corpus.

## Tier 1: Compliance and privacy itself

Microsoft Compliance site (`/compliance/`):

- **Regulatory offerings** (`/compliance/regulatory/`, 68 pages) + **GDPR** (31)
  - Healthcare & life sciences (US-relevant): HIPAA/HITECH, HITRUST, FDA CFR Title 21 Part 11, GxP
    (not US: ASIP HDS France, NEN-7510 Netherlands)
  - Financial services (US): 23 NYCRR Part 500, FFIEC, GLBA, SEC 17a-4 / SEC 18a-6 / FINRA 4511 /
    CFTC 1.31, SOX; plus PCI DSS (global) and KY3P (vendor risk)
  - US Government (12): CJIS, DFARS, DoD IL2, DoD IL5, EAR, FedRAMP, FIPS 140-2, IRS 1075, ITAR,
    NIST 800-171, NIST CSF, Section 508 VPATs
  - Global (13): CIS Benchmark, CSA-STAR, CyberGRX, ISO 22301/27001/27017/27018/27701/42001,
    SOC 1/2/3, WCAG
  - Education: FERPA (US)
  - Regional (Americas, Asia Pacific, EMEA): out of scope for now
  - GDPR: overview, action plan, accountability checklists, data subject requests, breach
    notification, DPIAs (EU; later)
- **Service assurance / Service Trust** (`/compliance/assurance/`, 72 pages): architecture, AI,
  audit logging, datacenter security, encryption and keys, governance/risk/compliance, identity
  and access, network security, personnel, privacy and data management, resiliency and
  continuity, security development and operations, incident management, supplier management,
  threat and vulnerability management
- **US government** (`/compliance/us-government/`, 3): JWCC, CMMC, federal contract vehicles
- **DORA** (`/compliance/dora/`, 3): EU financial services (later)
- **Australia / New Zealand** (`/compliance/anz/`, 57): PSPF Purview guide, ACSC Essential Eight,
  ASD blueprints (later)
- **Microsoft Priva** (11) + the "Privacy in Purview" page (1)

## Tier 2: AI governance

- **Microsoft 365 Copilot hub** (`/copilot/`, 135): Plan, Implement, Adopt, Manage (72),
  Improve; security, privacy and Responsible AI pages
- **Microsoft Agent 365** (`/microsoft-agent-365/`, 172 entries, ~126 its own): discover and
  monitor agents, manage agents/tools/identity, security and risks, data protection and
  compliance, extend agents

## Tier 3: Where Purview policies are enforced (compliance subsections only)

- **Exchange Online**: Security and compliance (messaging records management, journaling,
  S/MIME, MTA-STS, DANE; 20) + Mail flow rules (19)
- **SharePoint / OneDrive**: Compliance (7), Sharing (21), Security and access control (6),
  SharePoint Advanced Management (37), Version history (16)
- **Teams**: Security, compliance, and privacy (39); Industries and government guidance (39,
  includes Teams for Healthcare and Teams for Government)
- **Microsoft 365 Enterprise**: Data Residency (42)
- **Microsoft Fabric**: Governance (55, includes Purview in Fabric)
- **Power Platform admin**: Security (100, includes DLP policies)

## Tier 4: Identity, device and cloud controls auditors ask about

- **Entra ID Governance** (190): access reviews, entitlement management, lifecycle workflows
- **Entra Conditional Access** (83)
- **Intune**: Compliance and Conditional Access (28); wider "Secure devices and data" (173)
- **Defender for Cloud Apps** (206): app discovery, app governance, session controls
- **Azure Policy** (84)
- **Defender for Cloud**: Posture management (74 of 466; the other sections were done later, see Security operations), incl. regulatory compliance dashboard

## Tier 5: Further controls auditors ask about (added 2026-12-16)

Sized 2026-12-16 from each doc set's table of contents. Counts are pages not yet converted.

- **5A. Entra identity: privileged access, risk and logs** (154). **Done 2026-12-16** (153 pages; one URL redirects to a page in the same set)
  - Privileged Identity Management (45; `/entra/id-governance/privileged-identity-management/`,
    a separate table of contents from the Entra ID Governance set done in Tier 4A)
  - ID Protection (27): risk policies, risky users and sign-ins
  - Monitoring and health (82): audit and sign-in logs, log retention, diagnostic settings,
    workbooks
- **5B. Microsoft cloud security benchmark** (`/security/benchmark/azure/`, 192): MCSB v2
  controls (15), Azure security baselines per service (126), earlier benchmark versions (49).
  The controls map to NIST, PCI DSS and CIS; the earlier versions could be skipped (143 without them)
- **5C. Key management** (193): Azure Key Vault (138 across its general, keys, secrets and
  certificates tables of contents; 45 are SDK quickstarts and tutorials that could be skipped)
  and Managed HSM (55)
- **5D. Microsoft Security Exposure Management** (`/security-exposure-management/`, 55): attack
  surface, exposure insights, critical asset management, initiatives
- **5E. Defender for IoT** (`/azure/defender-for-iot/organizations/`, 142): OT and IoT network
  monitoring, including connected medical devices

Total: 736 pages, or 642 without the earlier benchmark versions and the Key Vault SDK quickstarts.

Decided 2026-12-16: skip the 94 optional pages. 5B leaves out the earlier benchmark versions
(143 pages to do) and 5C leaves out the 45 Key Vault SDK quickstarts and tutorials (148 to do).

## Industry-specific, not compliance docs (optional)

- **Microsoft for Healthcare** (`/industry/healthcare/`, 123): Dynamics/Power Platform
  solutions, Fabric healthcare data, Teams integration, reference architectures
- **Microsoft for Financial Services** (`/industry/financial-services/`, 30): cloud platform,
  compliance program and control areas, reference architectures (SWIFT, Murex, batch)

## Security operations (added 2026-12-14)

- **Defender XDR** (357)
- **Defender for Office 365** (194)
- **Microsoft Sentinel** (396; partner/ISV publishing pages left out)
- **Microsoft Defender for Endpoint** (576; API reference kept)
- **Microsoft Defender for Identity** (82)
- **Microsoft Defender for Cloud**, remaining sections (388)
- **Microsoft Defender Vulnerability Management** (38) + **Defender for Cloud Apps** REST API reference (38)

## Out of scope

The rest of the hub (Dynamics apps, developer tools, Windows, Surface, etc.).
