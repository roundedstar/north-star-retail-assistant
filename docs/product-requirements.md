# Product requirements: Northstar Store Operations Assistant

## Product goal

Help Northstar Apparel store employees locate approved operating guidance, understand its steps, and practice applying it. Northstar Apparel is fictional. The turnover, fragmented knowledge, inconsistent execution, and knowledge-visibility challenges are hypotheses to investigate, not claims about a real retailer.

## Users and needs

- Store employees need quick answers that show where the guidance came from and whether it applies to their situation.
- Store managers need staff to follow consistent processes and a future view of recurring questions and training needs.
- Policy owners need traceability and a way to keep superseded instructions from being presented as current.

## MVP scope

1. A clear, responsive question-and-answer interface.
2. Six fictional SOP/policy documents: returns and exchanges, damaged stock, inventory discrepancy, stock transfer, opening/closing, and complaint escalation.
3. Document ingestion with category, version, effective date, status, and audience metadata.
4. Hybrid retrieval (keyword plus semantic), relevance filtering, and cited answers.
5. Grounded Gemini answer generation with a no-support fallback and escalation guidance when documents require it.
6. A small structured evaluation set covering answerability, expected sources, and escalation.

## Out of scope for the first usable assistant

Live inventory/POS integration, employee records, production authentication, manager analytics, automated policy authoring, and autonomous action execution. These require separate access and safety design.

## Success measures

Measure retrieval relevance and expected-source recall, citation correctness, answer support by retrieved passages, correct abstention for unsupported questions, and appropriate escalation on ambiguous/sensitive cases. Use a reviewed dataset and report the sample size and results; a demo alone is not evidence of quality.

## Product rules

- Use fictional source material only; never add real company data or confidential business information.
- Show source title, version, and effective date with every supported response.
- Prefer current, effective documents; do not silently treat drafts or superseded versions as authoritative.
- Do not invent a rule, exception, approval, refund method, or inventory action.
- Ask for missing context or direct the employee to a manager where the source says a decision requires judgment or approval.
- Keep the employee responsible for checking the source and using operational judgment.

## Assumptions and open product questions

- Initial content is globally applicable to fictional Australian stores; store-specific and role-based restrictions are represented in metadata but not enforced by the scaffold.
- Policy owners will eventually supply authoritative approved material and effective dates.
- The initial interface is English-only and desktop/mobile web.
- Discover actual pain points through employee and manager research before treating the business hypotheses as established.
