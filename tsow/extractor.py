"""Source extraction and prompt construction for user prompt, questionnaire and transcript."""
import json
import re
from difflib import SequenceMatcher
from pathlib import Path
from .llm import LLMError
from .loaders import read_any
from . import rules

def _normalize_evidence_text(text: str) -> str:
    """Normalize typography, punctuation markers and whitespace for quote matching."""
    text = re.sub(r"[‘’]", "'", str(text or ""))
    text = re.sub(r"[“”]", '"', text)
    text = re.sub(r"[–—]", "-", text)
    text = re.sub(r"[•*_`>|]+", " ", text)
    return re.sub(r"\s+", " ", text).strip().casefold()


def verify_evidence(quote: str, source_text: str) -> str:
    """Classify a model-provided quote as verified, partial, unverified or absent."""
    normalized_quote = _normalize_evidence_text(quote)
    if not normalized_quote:
        return "none"
    normalized_source = _normalize_evidence_text(source_text)
    if normalized_quote in normalized_source:
        return "verified"
    if len(normalized_quote) < 12:
        return "unverified"
    match = SequenceMatcher(
        None, normalized_quote, normalized_source, autojunk=False
    ).find_longest_match(0, len(normalized_quote), 0, len(normalized_source))
    return "partial" if match.size >= 0.8 * len(normalized_quote) else "unverified"



def _source_has_explicit_bu(text: str) -> tuple[bool, str]:
    """Find only explicit Intel BU assignments; deployment context is insufficient."""
    t = re.sub(r"\s+", " ", str(text or ""))
    patterns = [
        r"\b(?:intel\s+)?(?:business\s+unit|BU)\s*(?:is|:|=|under|->|-)\s*(cloud\s*(?:,|and|&)\s*edge|cloud|edge)\b",
        r"\b(?:aligned|assigned|aligned\s+under)\b.{0,50}\b(?:cloud\s*(?:,|and|&)\s*edge|cloud|edge)\s+(?:BU|business\s+unit)\b",
        r"\b(?:cloud\s*(?:,|and|&)\s*edge|cloud|edge)\s+(?:BU|business\s+unit)\b",
    ]
    for pat in patterns:
        m = re.search(pat, t, re.I)
        if m:
            v = m.group(1) if m.lastindex else m.group(0)
            low = v.casefold()
            c, e = "cloud" in low, "edge" in low
            return True, "Cloud, Edge" if c and e else ("Cloud" if c else "Edge")
    return False, ""


def _source_guard(key: str, value: str, source_text: str) -> tuple[str, list]:
    """Reject obvious cross-source contamination and unsupported embellishments."""
    actions = []
    low = source_text.casefold()
    if key == "bu":
        ok, assigned = _source_has_explicit_bu(source_text)
        if not ok:
            return "", ["Rejected BU: no explicit Intel BU assignment in this source"]
        return assigned, (["Validated explicit Intel BU assignment"] if value else [])
    if key == "product_name" and value:
        # Product names should be named entities, not paraphrased product descriptions.
        norm_src = re.sub(r"\W+", " ", low)
        norm_val = re.sub(r"\W+", " ", value.casefold()).strip()
        if norm_val and norm_val not in norm_src:
            return "", ["Rejected product name: exact product name is not present in this source"]
    if key in ("intel_contact", "isv_contact") and value:
        # Remove role/designation annotations unless the designation itself appears in source.
        parts = []
        for person in re.split(r"[,;\n]", value):
            person = person.strip()
            person = re.sub(r"\s*\(([^()]*)\)", lambda m: m.group(0) if m.group(1).casefold() in low else "", person)
            if person:
                parts.append(person)
        guarded = ", ".join(parts)
        if guarded != value:
            actions.append("Removed contact role/designation not stated in this source")
        value = guarded
    if key == "model_optimizations" and value:
        tokens = re.findall(r"\b(?:INT\s?[0-9]{1,2}|FP\s?[0-9]{1,2}|BF\s?16|TF\s?32|NF4|MXFP4)\b", value, re.I)
        kept = [tok for tok in tokens if re.search(re.escape(re.sub(r"\s+", "", tok)), re.sub(r"\s+", "", source_text), re.I)]
        guarded = ", ".join(dict.fromkeys(re.sub(r"\s+", "", x).upper() for x in kept))
        if guarded != value:
            actions.append("Removed precision formats not explicitly present in this source")
        value = guarded
    if key == "intel_software_stack" and value:
        parts = [x.strip() for x in re.split(r"[,;\n]", value) if x.strip()]
        kept = [x for x in parts if x.casefold() in low]
        guarded = ", ".join(kept)
        if guarded != value:
            actions.append("Removed Intel software names not explicitly present in this source")
        value = guarded
    return value, actions

INSTRUCTIONS = json.loads((Path(__file__).parent / "assets" / "instructions.txt").read_text(encoding="utf-8"))
SECTIONS = INSTRUCTIONS["sections"]
FIELD_INFORMATION = INSTRUCTIONS["fields"]
BY_KEY = {f["key"]: f for f in FIELD_INFORMATION}
FIELD_ORDER = [f["key"] for f in FIELD_INFORMATION]
LLM_FIELDS = [f["key"] for f in FIELD_INFORMATION if f["owner"] == "llm"]
ARRAY_FIELDS = {"intel_contact", "isv_contact", "ai_workload", "intel_software_stack", "models", "model_optimizations", "intel_target_hardware", "performance_metrics", "success_criteria", "dependencies"}
FIELD_GROUPS = [
    ["company_name", "product_name", "bu", "intel_contact", "isv_contact", "value_proposition", "use_case"],
    ["ai_workload", "models", "model_optimizations", "intel_software_stack", "os", "intel_target_hardware"],
    ["performance_metrics", "success_criteria", "dependencies"],
]
SOURCES = INSTRUCTIONS["source_instructions"]


def system_prompt():
    """Load the shared system-level instructions from the assets directory."""
    return (Path(__file__).parent / "assets" / "system_prompt.txt").read_text(encoding="utf-8").strip()


def render_field_guide(keys, profile="compact", use_aliases=False):
    """Render field definitions and field-specific rules for the requested extraction call."""
    out = []
    for key in keys:
        f = BY_KEY[key]
        lines = [f'"{key}" ({f["label"]}): {f["definition"]}']
        lines.extend(f"  - {rule}" for rule in f["rules"])
        lines.append(f'  Format: {f["format"]}')
        if f.get("avoid"):
            lines.append("  Leave out: " + "; ".join(f["avoid"]))
        if use_aliases and f.get("aliases"):
            lines.append("  Form labels that mean this field: " + ", ".join(f["aliases"]))
        out.append("\n".join(lines))
    return "\n\n".join(out)


def json_schema(keys):
    """Build the JSON response schema for the requested field keys."""
    props = {}
    for key in keys:
        value_type = {"type": "array", "items": {"type": "string"}} if key in ARRAY_FIELDS else {"type": "string"}
        props[key] = {"type": "object", "properties": {"value": value_type, "evidence": {"type": "string"}},
                      "required": ["value", "evidence"], "additionalProperties": False}
    return {"type": "object", "properties": props, "required": list(keys), "additionalProperties": False}


def few_shot_examples(source_label):
    """Return a source-type-specific fictional example of the required JSON structure."""
    label = source_label.casefold()
    if "questionnaire" in label:
        example = {"company_name": {"value": "Northstar Vision Ltd.", "evidence": "Company: Northstar Vision Ltd."},
                   "product_name": {"value": "RoadSight", "evidence": "Product: RoadSight"},
                   "use_case": {"value": ["Road incident detection", "Vehicle classification"], "evidence": "Use cases: road incident detection and vehicle classification."}}
    elif "transcript" in label or "meeting" in label:
        example = {"intel_target_hardware": {"value": ["Intel Xeon 6 - proposed"], "evidence": "We could evaluate Intel Xeon 6 for this workload."},
                   "success_criteria": {"value": ["Evaluate whether p95 latency can be reduced below 80 ms"], "evidence": "We should evaluate whether p95 latency can be reduced below 80 ms."},
                   "dependencies": {"value": [], "evidence": ""}}
    else:
        example = {"company_name": {"value": "Northstar Vision Ltd.", "evidence": "The partner is Northstar Vision Ltd."},
                   "value_proposition": {"value": "The engagement could improve on-premises video analytics performance.", "evidence": "We want to improve video analytics performance on-premises."},
                   "product_name": {"value": "", "evidence": ""}}
    return ("SOURCE-TYPE EXAMPLE (fictional, partial excerpt to demonstrate extraction and JSON shape; never copy facts. "
            "The actual response must still contain EVERY requested field key):\n" + json.dumps(example, ensure_ascii=False, indent=2))


def build_messages(source_label, source_notes, document, keys=None, profile="full", use_aliases=False):
    """Build the system and user messages for one source-specific extraction request."""
    keys = list(keys or LLM_FIELDS)
    user = (
        f"SOURCE TYPE: {source_label}\n{source_notes.strip()}\n\n"
        "STRICT SOURCE-GROUNDING RULES (higher priority than examples):\n"
        "- Extract facts only from the DOCUMENT supplied below. The field guide and examples explain categories and formatting; they are NOT source material.\n"
        "- Never copy any company, product, person, hardware, model, metric, target, or other factual value from an example.\n"
        "- If a field has no supporting information in this document, return an empty string or empty array for that field. Do not fill it from examples, industry knowledge, assumptions, or typical values.\n"
        "- A field may be populated only from this document. The evidence quote must be an exact or near-exact supporting passage from this document.\n"
        "- Do not treat the source filename, run name, folder name, prompt examples, or field-guide examples as evidence.\n"
        "- If a value is present but you cannot quote it exactly, still return the best source-grounded value and leave evidence empty; do not invent a quote.\n\n"
        f"FIELD GUIDE\n{render_field_guide(keys, profile='full', use_aliases=use_aliases)}\n\n"
        f"DOCUMENT START\n{document.strip()}\nDOCUMENT END\n\n"
        "FINAL CHECK: Before returning each field, verify that its value is supported by the DOCUMENT between DOCUMENT START and DOCUMENT END. "
        "If the only support is in the examples or instructions, return an empty value. "
        f"Return exactly these keys, in this order: {', '.join(keys)}. "
        'Each key holds {"value": <string or array as specified>, "evidence": "exact supporting quote or empty string"}. JSON only.'
    )
    return [{"role": "system", "content": system_prompt()}, {"role": "user", "content": user}]


def extract_source(source_name, data, filename, llm, profile="full", calls_per_source=1, progress=None):
    """Extract all requested fields from one source, clean each value and verify its evidence quote."""
    spec = SOURCES[source_name]
    text = data.strip() if isinstance(data, str) else read_any(data, filename).strip()
    if not text:
        raise ValueError(f"No readable text in {filename or source_name} (scanned PDF? OCR is not included).")
    result = {"source": source_name, "label": spec["label"], "ok": False, "error": None,
              "fields": {k: {"value": "", "evidence": "", "evidence_status": "none", "python_processing": {"raw_llm_value": "", "cleaned_value": "", "actions": []}} for k in FIELD_ORDER},
              "meta": {"calls": [], "chars": len(text), "warnings": []}}
    groups = FIELD_GROUPS if int(calls_per_source) == 3 else [LLM_FIELDS]
    errors = []
    for gi, keys in enumerate(groups, 1):
        messages = build_messages(spec["label"], spec["notes"], text, keys, profile, spec["use_aliases"])
        estimate = sum(len(m["content"]) for m in messages) / 3.3 + llm.max_tokens
        if estimate > llm.num_ctx:
            result["meta"]["warnings"].append(f"Call {gi}: estimated {int(estimate)} tokens > context {llm.num_ctx}. Raise model context length.")
        if progress:
            progress(f"{spec['label']}: call {gi}/{len(groups)} ...")
        try:
            parsed, meta = llm.chat_json(messages, json_schema(keys))
            result["meta"]["calls"].append({"fields": keys, **meta})
        except LLMError as exc:
            errors.append(f"call {gi}: {exc}")
            result["meta"]["calls"].append({"fields": keys, "error": str(exc)})
            continue
        for key in keys:
            item = parsed.get(key, {})
            item = item if isinstance(item, dict) else {"value": str(item), "evidence": ""}
            raw_value = item.get("value", "")
            raw_display = "\n".join(str(x) for x in raw_value) if isinstance(raw_value, (list, tuple)) else str(raw_value or "")
            value = rules.clean_value(key, raw_value)
            guard_actions = []
            value, guard_actions = _source_guard(key, value, text)
            if isinstance(value, list):
                value = "\n".join(f"- {x}" for x in value) if len(value) > 1 else (value[0] if value else "")
            actions = list(guard_actions)
            if raw_display.strip() != value.strip() and not actions:
                actions.append("Applied field cleaner / normalization")
            quote = str(item.get("evidence", "") or "")
            status = verify_evidence(quote, text)
            if not value:
                quote, status = "", "none"
            if value and status != "verified":
                result["meta"]["warnings"].append(f"{key}: extracted value retained; evidence status is {status}.")
            if quote and status != "verified":
                actions.append(f"Evidence quote check: {status}; value retained for human review")
            result["fields"][key] = {"value": value, "evidence": quote, "evidence_status": status,
                "python_processing": {"raw_llm_value": raw_display, "cleaned_value": value, "actions": actions or ["No value change by Python cleaner"]}}
    result["ok"] = not errors
    result["error"] = "; ".join(errors) or None
    return result
