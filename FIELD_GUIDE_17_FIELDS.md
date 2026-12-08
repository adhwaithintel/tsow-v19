# TSOW Generator TSOW Generator — 17-field definition and extraction guide

## How extraction works

1. The app sends the user prompt, questionnaire and transcript to the LLM as separate source calls. Each call sees only its own source.
2. The LLM extracts the fields marked `LLM` below and returns a value plus an optional evidence quote. Evidence is checked separately; a missing quote does not erase an extracted value.
3. The LLM extracts CRM Salesforce IDs from each source, including the user prompt, and must copy the identifier exactly as written.
4. Python merges source candidates in this order: **User Prompt → Questionnaire → Transcript**. Priority resolves conflicts; silence in a higher-priority source does not erase complementary lower-priority information.
5. Python applies only the approved conditional defaults listed below, and the UI shows the reason when a rule/default is applied. These defaults are candidate suggestions, not proof of an agreed technical decision.
6. The user reviews and edits the final values before PDF/PPTX export.

## All 17 fields

| # | Field | Owner | Definition and extraction | Default / deterministic rule |
|---:|---|---|---|---|
| 1 | **Company Name** (`company_name`) | LLM | The external company (ISV) whose product is being optimised with Intel. Use the ISV's official name as written; keep a stated abbreviation. If several companies appear, choose the ISV whose solution is in scope. | No fixed default. Extract the ISV whose solution is being optimized; identify it from questionnaire details, transcript title, speaker affiliations and discussion context. |
| 2 | **Product Name** (`product_name`) | LLM | The named product, platform or solution being optimised. Use the stated product name only; never build a name from a description. Leave empty if no product name is stated. | No fixed default. Extract the named product/platform from any source. It may appear only in the transcript; never substitute the company name or underlying model. |
| 3 | **BU** (`bu`) | LLM | Intel business unit for the engagement: Cloud or Edge. An explicitly stated Intel BU always wins. Otherwise infer from deployment: cloud-hosted -> Cloud; customer-owned/on-premises servers, industrial systems, local devices or client PCs -> Edge. Answer 'Cloud, Edge' only if both deployments are genuinely in scope. | No fixed value. Explicit Intel BU assignment wins. Otherwise infer Cloud from cloud-hosted deployment and Edge from customer-owned/on-prem/local/client/industrial deployment. Both -> Cloud, Edge. AI DC is outside this tool’s current scope. Python has a fallback when the model leaves it blank. |
| 4 | **Intel Contact** (`intel_contact`) | LLM | Named Intel employees in the engagement. Include only people the document clearly identifies as Intel (stated affiliation or Intel role such as IEM or TSE). Add the role in parentheses when stated. | No fixed default. Extract named Intel participants from transcript speaker labels or explicit affiliation; preserve separate names and include roles only when stated. |
| 5 | **ISV Contact** (`isv_contact`) | LLM | Named people from the ISV company. Include only people clearly identified as ISV/company staff; keep title or role in parentheses. A speaker is not ISV staff just because they are not from Intel. | No fixed default. Extract named client/ISV participants; do not assume every non-Intel speaker belongs to the ISV. |
| 6 | **CRM Contact** (`crm_contact`) | LLM | Salesforce CRM record ID or Salesforce record URL supplied in the source. | No default. The LLM extracts a labelled Salesforce/CRM ID or record URL from each source, including the user prompt, and copies it exactly. It must not infer, reconstruct, truncate or reformat an ID; unrelated IDs are excluded. |
| 7 | **Value Proposition** (`value_proposition`) | LLM | Why this engagement matters: the problem solved, the benefit, and why Intel's platform or collaboration is relevant. Use only what the document states; do not add revenue, adoption or market claims. Keep possible outcomes conditional ('could', 'potential') when they are opportunities, not commitments. Add an Intel benefit only if the document supports one. | No fixed default. LLM drafts the Intel-facing business value from supported customer workload + Intel platform relevance + credible outcomes. It must not invent revenue, adoption, market or co-marketing claims. |
| 8 | **Use Case** (`use_case`) | LLM | What the product does in practice: application domain and the distinct AI tasks. Describe the actual scenario, input, processing and output in concise language. Prefer one short paragraph or 2-3 meaningful bullets; combine related actions and remove repetition. Do not exceed three bullets unless the user manually expands the final value. | No fixed default. LLM describes the customer application, scenario, inputs, processing and outputs. Final formatting is condensed to one paragraph or at most 2–3 meaningful bullets. |
| 9 | **AI Workload** (`ai_workload`) | LLM | Six main categories only: CV, NLP, LLM, GenAI, GNN and VLM. OCR/document-image processing generally falls under CV; text-only language tasks fall under NLP. VLM requires joint visual-and-language processing; separate CV plus an LLM querying metadata is CV, LLM—not VLM. | No fixed default. LLM classifies actual model/task categories. CV plus a separate LLM that queries stored metadata is CV, LLM—not VLM. VLM requires joint vision-and-language processing. |
| 10 | **Intel Software Stack** (`intel_software_stack`) | LLM | Intel software products explicitly named for the optimisation or deployment path. Extract named Intel software products when explicitly present. If none are named, apply the approved post-merge defaults: AI PC, local/client CPU, Panther Lake or local edge device -> OpenVINO; Xeon together with a dedicated/discrete accelerator -> LLM-Scaler. Defaults are candidate recommendations, not source-confirmed commitments; do not add unrelated Intel tools. | Conditional default only when no explicit Intel software product is extracted: Xeon + dedicated/discrete accelerator -> LLM-Scaler; AI PC/client CPU/local PC/Panther Lake/local edge -> OpenVINO. These are suggested defaults, not confirmed deployed products. |
| 11 | **Models** (`models`) | LLM | Named AI/ML models and architectures used or planned. List every named model, not only the main one; keep exact names, versions and sizes. Include named adapters (e.g. LoRA) and graph model types (GNN, TGN) that are part of the design. Mark roles when stated (CV, VLM, main, candidate). | No fixed default. LLM extracts every named model and architecture, preserving versions, sizes and roles. Display as comma-separated, capitalized items; no bullets. |
| 12 | **Model Optimizations** (`model_optimizations`) | LLM | Precision formats explicitly mentioned for the optimised models. Extract explicit precision formats if supplied. If no explicit format is supplied, apply approved post-merge defaults: CV workload -> INT4, INT8, FP16, FP32; otherwise very large model or Xeon system -> INT4, INT8; otherwise standard LLM -> INT8, FP16, FP32. Defaults are candidate formats, not confirmed commitments. | Conditional default only when no explicit precision format is extracted: CV -> INT4, INT8, FP16, FP32; otherwise very large model or Intel Xeon system -> INT4, INT8; otherwise standard LLM -> INT8, FP16, FP32. CV takes precedence over Xeon. Defaults are candidate formats, not confirmed commitments. |
| 13 | **OS** (`os`) | LLM | Operating system and version of the workload environment. Keep the exact name and version. Use separate lines only if training and inference differ. | No fixed default. Extract the client workload operating system and version; keep languages, frameworks and containers out. |
| 14 | **Intel Target Hardware** (`intel_target_hardware`) | LLM | Intel hardware that is targeted, preferred, proposed or evaluated for the optimisation. Intel hardware only. The ISV's current NVIDIA/AMD hardware is NOT the Intel target; leave it out. Keep family, codename, SKU and accelerator count exactly as written; never guess a SKU. Preserve the hardware family/codename as stated. Do not append status words such as proposed, preferred or under evaluation to the displayed hardware name; status can remain in evidence/context if relevant. | No fixed default. Extract Intel target platform/family/SKU from questionnaire and transcript; use precise agreed transcript details when present. Display hardware name without proposed/preferred status wording. |
| 15 | **Performance Metrics** (`performance_metrics`) | LLM | Names of the measures used to judge performance (not their target values). Give metric names and useful sub-types: throughput, FPS, end-to-end latency, p95/p99 latency, accuracy, recall, concurrency, memory, power, cost. No numbers or thresholds here; they belong in Success Criteria. | No fixed default. Extract metric names only (e.g. latency, throughput, FPS, accuracy, concurrency); no numeric targets. Display comma-separated and capitalized. |
| 16 | **Success Criteria** (`success_criteria`) | LLM | Measurable targets and the conditions under which they apply. Keep numbers, units, operators (<, <=, >=), percentiles, workload, concurrency, baseline and hardware exactly. Keep status words (target, proposed, evaluate). Do not turn an aspiration into a commitment or invent a number. Include a non-numeric condition only when stated as acceptance (e.g. 'maintain baseline accuracy'). | No fixed default. Extract explicit measurable targets and acceptance conditions; preserve numbers, units, operators, percentiles, concurrency and status wording. |
| 17 | **Dependencies** (`dependencies`) | LLM | Only explicitly supported items: Hardware availability; Virtual machine availability; Availability of client benchmarks/client scripts; Self-optimization (customer-led); Co-development optimization; TSE-led optimization. No dependency defaults. | No defaults. If none of the six approved items is explicitly stated, leave Dependencies empty. |

## Approved defaults — exact precedence

### Intel Software Stack
1. If an Intel software product is explicitly extracted from any source, keep the explicit product(s).
2. If none is named and the platform context shows **Xeon + dedicated/discrete accelerator**, default to **LLM-Scaler**.
3. Otherwise, if the platform context shows **AI PC / Core Ultra / client CPU / local PC / Panther Lake / local edge device**, default to **OpenVINO**.
4. If neither condition is supported, leave blank. Do not recommend extra Intel tools.

### Model Optimizations
1. Explicit precision formats from the sources take priority.
2. If no explicit precision is extracted and workload includes **CV**, default to **INT4, INT8, FP16, FP32**. CV takes priority even if Xeon is also present.
3. Otherwise, if a **very large model** is explicitly identified or the Intel target system is **Xeon**, default to **INT4, INT8**.
4. Otherwise, if workload is a **standard LLM**, default to **INT8, FP16, FP32**.
5. If none applies, leave blank. The code does not invent a numeric threshold for “very large model”.

### BU
- Explicit BU assignment wins over deployment inference.
- If no explicit BU is extracted, cloud deployment -> **Cloud**; customer-owned/on-prem/local/industrial/client/edge deployment -> **Edge**; both -> **Cloud, Edge**.
- AI DC is not a current output option.

### Dependencies
- Supported ownership labels: **TSE-led optimization**, **Self-optimization (customer-led)**, **Co-development optimization**.
- Add **Availability of client benchmarks/client scripts** when the source says client/customer scripts must be shared, provided, sent, or are their own required scripts.
- Add **Hardware availability** or **Virtual machine availability** only when the source explicitly states they are required.
- Do not add datasets, weights, repositories, licenses, meetings, personnel or generic Intel access as dependencies.

## Fields with no automatic default

Company Name, Product Name, Intel Contact, ISV Contact, CRM Contact, Value Proposition, Use Case, AI Workload, Models, OS, Intel Target Hardware, Performance Metrics and Success Criteria have no generic fill-in value. They must come from the source material or remain blank. CRM Contact is extracted by the LLM only when a Salesforce/CRM ID or record URL is present in that source; it must be copied exactly.

## Salesforce CRM ID extraction

CRM Contact is now part of the normal LLM extraction request for every source. The model must copy any explicitly supplied 15- or 18-character Salesforce ID or Salesforce record URL exactly, including IDs with `006` or custom object prefixes. It must leave the field blank when the source does not contain one and must not infer or reconstruct identifiers.

## Important interpretation limits

- An evidence quote verifies that a quote appears in the source; it does not prove the model interpreted it correctly.
- A conditional default is not a source-confirmed implementation decision. It is displayed as a candidate for human review.
- VLM means a model jointly processing visual and language input. CV detections followed by a separate LLM querying stored metadata remain CV, LLM.
- No internet research is used to fill TSOW fields. External information could introduce unsupported claims and is not part of this extraction workflow.
