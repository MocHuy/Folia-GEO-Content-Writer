# N3.1 Source Trust Tiers

This document defines the classification criteria and proposed domain tier assignments for web source ingestion in Folio, per requirement N3.1.

## 1. Classification Criteria

Folio categorizes crawled web sources into three trust tiers (A, B, C) to guide evidence weighting, citation prominence, and fact-checking reliability.

| Tier | Category | Criteria | Typical Sources |
| --- | --- | --- | --- |
| **A** | **Authoritative & Government** | Official government agencies, international intergovernmental organizations, statutory regulatory authorities. Rigorous peer/legal review, public accountability, authoritative health and safety standards. | WHO, FDA, NHS, Ministries of Health, ISO standards |
| **B** | **Reputable Press & Industry** | Established technical publications, professional industry associations, recognized trade organizations, peer-reviewed trade journals. Domain-specific expertise and professional editorial review. | Specialty Coffee Association (SCA), National Coffee Association (NCA) |
| **C** | **Wikis & User-Generated Content** | Openly-editable encyclopedias, community forums, personal blogs, user-generated content. Useful for general background and discovery, but subject to community edits without centralized editorial liability. | Wikipedia (vi/en), community forums, blogs |

## 2. Proposed Tier Assignments for Allowed Domains

Current allowlisted domains in `DEFAULT_DOMAINS` are mapped as follows:

| Domain | Proposed Tier | Rationale |
| --- | :---: | --- |
| `www.fda.gov` | **A** | U.S. Food and Drug Administration — official federal regulatory agency |
| `www.who.int` | **A** | World Health Organization — United Nations specialized agency for global health |
| `www.nhs.uk` | **A** | National Health Service (UK) — official national healthcare authority |
| `sca.coffee` | **B** | Specialty Coffee Association — global professional standards and trade association |
| `www.ncausa.org` | **B** | National Coffee Association of U.S.A. — established trade and technical association |
| `www.aboutcoffee.org` | **B** | Educational reference published by NCA USA — industry-curated guide |
| `coffeeassoc.com` | **B** | British / International Coffee Association — professional industry body |
| `vi.wikipedia.org` | **C** | Vietnamese Wikipedia — open collaborative encyclopedia |
| `en.wikipedia.org` | **C** | English Wikipedia — open collaborative encyclopedia |

> [!NOTE]
> These proposed assignments are subject to formal team review before being locked in. In the interim, this mapping operates in the codebase as the proposed baseline.

## 3. Configuration & Fallback Rules

- **Default for unknown domains**: Any allowlisted domain not explicitly mapped in `DEFAULT_DOMAIN_TIERS` defaults to **Tier C**.
- **Environment Override**: The mapping is configurable via the `RESEARCH_DOMAIN_TIERS` environment variable in `.env`.
  - Format: comma-separated `domain:TIER` (e.g. `domain1:A,domain2:B`) or JSON object `{"domain1": "A"}`.
  - Allowed tier values: only `A`, `B`, `C` (case-insensitive). Any other value is rejected with a descriptive error.
- **Fixture Sources**: Self-authored fixtures in the repository carry `trustTier: null`.

