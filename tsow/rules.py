"""Deterministic (Python) rules. These replace prompt instructions that small models follow unreliably.

Two stages:
  clean_value()      - applied to every value a model returns (per source): strips junk, enforces field rules.
  derive_defaults()  - applied once after merging: approved fallbacks for Model Optimizations and Intel Software Stack. Dependencies have no defaults.
"""
import re

EMPTY_WORDS = {"n/a", "na", "none", "null", "nil", "unknown", "not provided", "not mentioned", "not specified",
               "not stated", "not available", "tbd", "-", "--", "—"}


def _lines(value: str):
    """Split non-empty lines while trimming surrounding whitespace."""
    return [ln.strip() for ln in str(value or "").replace("\r", "").split("\n") if ln.strip()]


def _bullet(ln: str) -> str:
    """Remove a leading bullet marker from one extracted line."""
    return re.sub(r"^[\-\*•·]+\s*", "", ln).strip()


def _dedupe(items):
    """Remove duplicate values while preserving their original order."""
    seen, out = set(), []
    for i in items:
        k = re.sub(r"\W+", "", i).casefold()
        if k and k not in seen:
            seen.add(k)
            out.append(i)
    return out


# ------------------------------------------------------------------ per-field cleaners
NON_INTEL_SOFTWARE = {"pytorch", "torch", "onnx", "onnxruntime", "onnx runtime", "tensorrt", "cuda", "cudnn",
                      "deepstream", "vllm", "docker", "tensorflow", "triton", "nvidia triton", "tensorrt-llm",
                      "huggingface", "hugging face", "transformers", "kubernetes", "python", "sglang", "llama.cpp",
                      "ollama", "nccl", "rocm", "jetpack"}
INTEL_HW_WORDS = re.compile(r"intel|xeon|core\s*ultra|core\s*i\d|arc\b|battlemage|alchemist|gaudi|habana|granite|sapphire|"
                            r"emerald|sierra|clearwater|panther|lunar|meteor|arrow\s*lake|data\s*center\s*gpu|flex\s*\d|"
                            r"max\s*series|ponte|falcon\s*shores|jaguar\s*shores|crescent|npu|movidius|atom\b|\bgnr\b|\bspr\b|\bb(50|60|70|580|570)\b",
                            re.I)
PRECISION = re.compile(r"\b(INT\s?[0-9]{1,2}|UINT\s?[0-9]|FP\s?[0-9]{1,2}|BF\s?16|TF\s?32|NF4|MXFP4|W[48]A(?:8|16))\b", re.I)



def _clean_software(v):
    """Remove non-Intel software names and normalize the remaining software list."""
    items = []
    for part in re.split(r"[;\n]", v):
        p = _bullet(part)
        low = p.casefold()
        if p and not any(term in low for term in NON_INTEL_SOFTWARE):
            items.append(p)
    return ", ".join(_dedupe(items))


def _clean_hardware(v):
    """Keep Intel hardware references and remove proposal/status wording."""
    keep = []
    for ln in _lines(v):
        item = _bullet(ln)
        if not INTEL_HW_WORDS.search(item):
            continue
        item = re.sub(r"\s*[-–—:]\s*(proposed|preferred|under evaluation|for evaluation|candidate|new proposal)\b.*$", "", item, flags=re.I)
        item = re.sub(r"\s*\((proposed|preferred|under evaluation|for evaluation|candidate)\)", "", item, flags=re.I)
        keep.append(item.strip())
    return "\n".join(_dedupe(keep))


def _clean_precision(v):
    """Extract and normalize supported model precision formats."""
    found = [re.sub(r"\s+", "", m.group(1)).upper() for m in PRECISION.finditer(v)]
    return ", ".join(_dedupe(found))


def _clean_bu(v):
    """Accept only explicit BU labels: Cloud, Edge, or Cloud, Edge."""
    low = re.sub(r"\\s+", " ", str(v or "").strip().casefold())
    cloud = bool(re.search(r"\\bcloud\\b", low))
    edge = bool(re.search(r"\\bedge\\b", low))
    if cloud and edge:
        return "Cloud, Edge"
    if cloud:
        return "Cloud"
    if edge:
        return "Edge"
    return ""


def _clean_dependencies(v):
    """Keep only the approved ownership types and explicitly required resources."""
    out = []
    lines = [_bullet(ln) for ln in _lines(v)] or [str(v or "").strip()]
    for txt in lines:
        low = txt.casefold()
        if not low:
            continue
        negated = bool(re.search(r"\b(not|no|never|rejected|ruled out|instead of|rather than|not doing)\b", low))
        hypothetical = bool(re.search(r"\b(could|might|may|possible|option|consider|proposed)\b", low))
        if not negated and not hypothetical:
            if re.search(r"\b(tse|intel)\s*[- ]led\s+optim", low):
                out.append("TSE-led optimization")
            if re.search(r"\b(self|customer|client|isv)\s*[- ]led\s+optim", low):
                out.append("Self-optimization (customer-led)")
            if re.search(r"\b(co-development|joint development|jointly develop|co-develop)", low):
                out.append("Co-development optimization")

        # A client-owned script that must be shared/provided is a dependency,
        # even if the sentence does not literally use the word "dependency".
        script_terms = bool(re.search(r"\b(client|customer|their|our|your)\b.{0,50}\b(benchmark|inference|evaluation)?\s*scripts?\b|\b(benchmark|inference)\s+scripts?\b", low))
        script_required = bool(re.search(
            r"\b(required?|requirement|needs?|needed|depends? on|dependency|must provide|please provide|share[sd]?|send|deliver|availability of|package[sd]?|(?:uses?|using|runs?)\s+(?:(?:their|its)\s+)?own\s+scripts?)\b", low
        ))
        if script_terms and script_required and not negated:
            out.append("Availability of client benchmarks/client scripts")

        explicit_access = bool(re.search(r"\b(availability of|access to|provide(?:d)?|provision(?:ed|ing)?|make available|must have access|need access to)\b", low))
        explicit_resource = bool(re.search(r"\b(vm|virtual machine|hardware|machine|system|platform)\b", low))
        if explicit_access and explicit_resource and not negated:
            if re.search(r"\b(vm|virtual machine)\b", low):
                out.append("Virtual machine availability")
            elif re.search(r"\b(hardware|machine|system|platform)\b", low):
                out.append("Hardware availability")
    return _dedupe(out)


def _clean_ai_workload(v):
    """Normalize workload labels into a deduplicated comma-separated list."""
    return ", ".join(_dedupe([_bullet(p) for p in re.split(r"[,;\n]", v) if p.strip()]))


CLEANERS = {
    "intel_software_stack": _clean_software,
    "intel_target_hardware": _clean_hardware,
    "model_optimizations": _clean_precision,
    "bu": _clean_bu,
    "dependencies": _clean_dependencies,
    "ai_workload": _clean_ai_workload,
}
COMMA_FIELDS = {"intel_contact", "isv_contact", "models"}
LIST_FIELDS = {"use_case", "performance_metrics", "success_criteria", "dependencies", "intel_target_hardware"}


def clean_value(key: str, value) -> str:
    """Clean one extracted field immediately after its source-specific LLM response."""
    v = "\n".join(str(x) for x in value) if isinstance(value, (list, tuple)) else str(value or "")
    v = v.replace("\r", "").strip()
    v = re.sub(r"^```.*?\n|```$", "", v).strip()
    if v.casefold() in EMPTY_WORDS or re.fullmatch(r"(n/?a|not (provided|mentioned|specified|stated)).{0,40}", v, re.I):
        return ""
    if key in CLEANERS:
        return CLEANERS[key](v)
    if key in ("company_name", "product_name", "os"):
        return " ".join(v.split()) if key != "os" else "\n".join(_lines(v))
    if key in COMMA_FIELDS:
        items = []
        for part in re.split(r"[;\n]", v):
            item = _bullet(part).strip()
            if item:
                item = item[0].upper() + item[1:]
                items.append(item)
        return ", ".join(_dedupe(items))
    if key in LIST_FIELDS:
        ls = _dedupe([_bullet(ln) for ln in _lines(v)])
        if key == "use_case" and len(ls) > 3:
            # Group related extracted actions rather than allowing the template box to overflow.
            group_size = (len(ls) + 2) // 3
            grouped = ["; ".join(ls[i:i + group_size]) for i in range(0, len(ls), group_size)]
            ls = grouped[:3]
        if len(ls) > 1:
            return "\n".join(f"- {x[0].upper() + x[1:] if x else x}" for x in ls)
        return ls[0] if ls else ""
    return v

# ------------------------------------------------------------------ approved defaults
CLIENT_HW = re.compile(r"ai\s*pc|core\s*ultra|client|laptop|local\s*pc|\bpc\b|edge\s*device|npu|igpu|panther|lunar\s*lake|meteor\s*lake|arrow\s*lake", re.I)
DISCRETE_HW = re.compile(r"\barc\b|battlemage|\bb(50|60|70|580|570)\b|gaudi|discrete|dedicated|accelerator|data\s*center\s*gpu|\bgpu\b", re.I)




def derive_defaults(ctx: dict, source_texts="") -> dict:
    """Return approved conditional defaults for fields that remain empty.

    ctx contains the selected/merged field values. source_texts is the combined
    input text, used only to establish the Xeon + dedicated/discrete accelerator
    condition for the LLM-Scaler fallback.
    """
    out = {}
    wl = ctx.get("ai_workload", "") or ""
    hw = ctx.get("intel_target_hardware", "") or ""
    models = ctx.get("models", "") or ""
    source_blob = source_texts if isinstance(source_texts, str) else "\n".join(source_texts or [])
    context = "\n".join([hw, models, source_blob])

    # Model Optimizations: explicit model-returned formats always win.
    if not (ctx.get("model_optimizations") or "").strip():
        is_cv = bool(re.search(r"\bCV\b|computer vision", wl, re.I))
        xeon = bool(re.search(r"xeon|granite|sapphire|emerald|\bgnr\b", hw, re.I))
        big = bool(re.search(r"very\s+large\s+model", models, re.I))
        llm = bool(re.search(r"\bLLM\b", wl, re.I))
        if is_cv:
            out["model_optimizations"] = {"value": "INT4, INT8, FP16, FP32", "reason": "Default rule: CV workload"}
        elif big or xeon:
            out["model_optimizations"] = {"value": "INT4, INT8",
                                          "reason": "Default rule: " + ("very large model" if big else "Intel Xeon system")}
        elif llm:
            out["model_optimizations"] = {"value": "INT8, FP16, FP32", "reason": "Default rule: standard LLM workload"}

    # Intel Software Stack: explicit Intel software extracted from any source wins.
    if not (ctx.get("intel_software_stack") or "").strip():
        xeon = bool(re.search(r"xeon|granite|sapphire|emerald|\bgnr\b", hw, re.I))
        discrete = bool(re.search(
            r"\barc\b|battlemage|\bb(?:50|60|70|580|570)\b|gaudi|discrete|dedicated.{0,30}(?:accelerator|gpu)|(?:accelerator|gpu).{0,30}dedicated|\b(?:A100|H100|H200|B100|B200)\b|data\s*center\s*gpu",
            source_blob + "\n" + hw, re.I
        ))
        if xeon and discrete:
            out["intel_software_stack"] = {"value": "LLM-Scaler", "reason": "Default rule: Xeon system + dedicated/discrete accelerator"}
        elif re.search(r"ai\s*pc|core\s*ultra|client|laptop|local\s*pc|\bpc\b|edge\s*device|npu|igpu|panther|lunar\s*lake|meteor\s*lake|arrow\s*lake", context, re.I):
            out["intel_software_stack"] = {"value": "OpenVINO", "reason": "Default rule: AI PC / client / local edge platform"}

    # BU is never inferred from deployment topology. It must be explicitly assigned
    # in a source and is handled by source-level validation in extractor.py.
    return out

