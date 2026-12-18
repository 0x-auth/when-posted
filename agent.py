"""When-was-this-posted agent, traced with Sentry Agent Tracing.

A small open-weight model (Qwen2.5-1.5B-Instruct, Q4, llama.cpp on CPU) gets a
user question that contains a message link or ID. It may call one tool,
decode_message_time(platform, id), which reads the creation time straight out
of the ID (threadcoord). It must answer with that time, or say the ID carries
no time when the tool refuses.

    python agent.py --version v1      # naive agent
    python agent.py --version v2      # fixed agent
"""
import argparse, json, os, re, time
import sentry_sdk
from llama_cpp import Llama
from threadcoord import decode, has_time
from threadcoord import UndecodableID  # raised for IDs that carry no time

MODEL_PATH = "models/qwen2.5-1.5b-instruct-q4_k_m.gguf"
MODEL_NAME = "qwen2.5-1.5b-instruct-q4_k_m"
AGENT = "when-posted"

TOOL = {
    "name": "decode_message_time",
    "description": "Return the UTC creation time encoded in a message ID. "
                   "platform is one of slack, twitter, discord, gmail, uuid, reddit.",
    "parameters": {"type": "object",
                   "properties": {"platform": {"type": "string"}, "id": {"type": "string"}},
                   "required": ["platform", "id"]},
}

SYSTEM_V1 = (
    "You are a helpful assistant that finds out when online messages were posted. "
    "You can call a tool. To call it, reply with JSON only: "
    '{"tool": "decode_message_time", "args": {"platform": "...", "id": "..."}}. '
    "When you know the answer, reply with JSON only: "
    '{"answer": "..."}. '
    "Tool definition: " + json.dumps(TOOL)
)

SYSTEM_V2 = (
    "Reply with exactly one line of JSON and nothing else.\n"
    'Either {"tool":"decode_message_time","args":{"platform":P,"id":I}} '
    'or {"answer":A}.\n'
    "P must be one of: slack, twitter, discord, gmail, uuid, reddit.\n"
    "I is the ID exactly as given in HINTS, copied character for character.\n"
    "After a tool result, answer with the time it returned. "
    'If the tool returned "no_time", answer that the ID carries no time.'
)

# --- deterministic pre-parse used by v2 -------------------------------------
PATTERNS = [
    ("slack", re.compile(r"/archives/\w+/p(\d{10})(\d{6})")),
    ("slack", re.compile(r"\b(\d{10}\.\d{6})\b")),
    ("twitter", re.compile(r"(?:twitter|x)\.com/\w+/status/(\d+)")),
    ("discord", re.compile(r"discord(?:app)?\.com/channels/\d+/\d+/(\d+)")),
    ("gmail", re.compile(r"mail\.google\.com/mail/[^#\s]*#[^/\s]+/([0-9a-f]{16})")),
    ("reddit", re.compile(r"reddit\.com/r/\w+/comments/([0-9a-z]+)")),
    ("uuid", re.compile(r"\b([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\b")),
]


def hints(text):
    out = []
    for plat, rx in PATTERNS:
        for m in rx.finditer(text):
            ident = m.group(1) + ("." + m.group(2) if plat == "slack" and m.lastindex == 2 else "")
            if (plat, ident) not in out:
                out.append((plat, ident))
    return out


# --- the tool ---------------------------------------------------------------
def run_tool(args):
    with sentry_sdk.start_span(name=f"execute_tool {TOOL['name']}", attributes={"sentry.op": "gen_ai.execute_tool"}) as span:
        span.set_attribute("gen_ai.operation.name", "execute_tool")
        span.set_attribute("gen_ai.agent.name", AGENT)
        span.set_attribute("gen_ai.tool.name", TOOL["name"])
        span.set_attribute("gen_ai.tool.description", TOOL["description"])
        span.set_attribute("gen_ai.tool.call.arguments", json.dumps(args))
        try:
            plat = str(args["platform"]).strip().lower()
            ident = str(args["id"]).strip()
            if plat not in ("slack", "twitter", "discord", "gmail", "uuid", "reddit"):
                raise ValueError(f"unknown platform {plat!r}")
            if plat in ("twitter", "discord"):
                ident = int(ident)
            try:
                result = decode(plat, ident).when.isoformat()
            except UndecodableID:
                result = "no_time"
            span.set_attribute("gen_ai.tool.call.result", result)
            return result, None
        except Exception as e:
            span.status = "error"
            span.set_attribute("sentry.status.message", str(e)[:200])
            span.set_attribute("error.type", type(e).__name__)
            span.set_attribute("gen_ai.tool.call.result", f"error: {e}")
            return None, f"{type(e).__name__}: {e}"


# --- one model call ---------------------------------------------------------
def chat(llm, messages, system, response_format=None):
    with sentry_sdk.start_span(name=f"chat {MODEL_NAME}", attributes={"sentry.op": "gen_ai.chat"}) as span:
        span.set_attribute("gen_ai.operation.name", "chat")
        span.set_attribute("gen_ai.provider.name", "llama.cpp")
        span.set_attribute("gen_ai.request.model", MODEL_NAME)
        span.set_attribute("gen_ai.agent.name", AGENT)
        span.set_attribute("gen_ai.system_instructions", system)
        span.set_attribute("gen_ai.input.messages", json.dumps(messages[1:]))
        span.set_attribute("gen_ai.request.temperature", 0.2)
        span.set_attribute("gen_ai.request.max_tokens", 256)
        kw = {"response_format": response_format} if response_format else {}
        if response_format:
            span.set_attribute("gen_ai.output.type", "json")
        r = llm.create_chat_completion(messages=messages, temperature=0.2, max_tokens=256, seed=7, **kw)
        text = r["choices"][0]["message"]["content"] or ""
        u = r["usage"]
        span.set_attribute("gen_ai.response.model", MODEL_NAME)
        span.set_attribute("gen_ai.output.messages", json.dumps([{"role": "assistant", "content": text}]))
        span.set_attribute("gen_ai.response.finish_reasons", [r["choices"][0]["finish_reason"]])
        span.set_attribute("gen_ai.usage.input_tokens", u["prompt_tokens"])
        span.set_attribute("gen_ai.usage.output_tokens", u["completion_tokens"])
        span.set_attribute("gen_ai.usage.total_tokens", u["total_tokens"])
        return text, u


def parse(text):
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return None


# --- the agent --------------------------------------------------------------
SYSTEM_V3 = (
    "Pick the platform and the message ID to decode. "
    "Use one of the HINTS if any are given. Reply with JSON."
)
PLATFORMS = ["slack", "twitter", "discord", "gmail", "uuid", "reddit"]


def run_agent_v3(llm, question):
    """v3: the model only chooses (platform, id) under a JSON schema; the tool result is the answer."""
    h = hints(question)
    id_schema = {"type": "string", "enum": [i for _, i in h]} if h else {"type": "string"}
    schema = {"type": "object", "properties": {"platform": {"type": "string", "enum": PLATFORMS}, "id": id_schema},
              "required": ["platform", "id"]}
    user = question + "\nHINTS: " + (json.dumps([{"platform": p, "id": i} for p, i in h]) if h else "none found")
    messages = [{"role": "system", "content": SYSTEM_V3}, {"role": "user", "content": user}]
    stats = {"tool_calls": 0, "tool_errors": 0, "parse_failures": 0, "in_tok": 0, "out_tok": 0, "steps": 1}
    with sentry_sdk.start_span(name=f"invoke_agent {AGENT}", attributes={"sentry.op": "gen_ai.invoke_agent"}) as span:
        span.set_attribute("gen_ai.operation.name", "invoke_agent")
        span.set_attribute("gen_ai.agent.name", AGENT)
        span.set_attribute("gen_ai.request.model", MODEL_NAME)
        span.set_attribute("gen_ai.tool.definitions", json.dumps([TOOL]))
        span.set_attribute("gen_ai.input.messages", json.dumps(messages[1:]))
        text, u = chat(llm, messages, SYSTEM_V3, {"type": "json_object", "schema": schema})
        stats["in_tok"], stats["out_tok"] = u["prompt_tokens"], u["completion_tokens"]
        obj = parse(text)
        answer = None
        if obj is None:
            stats["parse_failures"] += 1
        else:
            stats["tool_calls"] += 1
            result, err = run_tool(obj)
            if err:
                stats["tool_errors"] += 1
            answer = result
        span.set_attribute("gen_ai.output.messages", json.dumps([{"role": "assistant", "content": answer}]))
        span.set_attribute("gen_ai.usage.input_tokens", stats["in_tok"])
        span.set_attribute("gen_ai.usage.output_tokens", stats["out_tok"])
        span.set_attribute("gen_ai.usage.total_tokens", stats["in_tok"] + stats["out_tok"])
        return answer, stats


def run_agent(llm, question, version, max_steps=4):
    if version == "v3":
        return run_agent_v3(llm, question)
    system = SYSTEM_V1 if version == "v1" else SYSTEM_V2
    user = question
    if version == "v2":
        h = hints(question)
        user = question + "\nHINTS: " + (json.dumps([{"platform": p, "id": i} for p, i in h]) if h else "none found")
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    stats = {"tool_calls": 0, "tool_errors": 0, "parse_failures": 0, "in_tok": 0, "out_tok": 0, "steps": 0}
    with sentry_sdk.start_span(name=f"invoke_agent {AGENT}", attributes={"sentry.op": "gen_ai.invoke_agent"}) as span:
        span.set_attribute("gen_ai.operation.name", "invoke_agent")
        span.set_attribute("gen_ai.agent.name", AGENT)
        span.set_attribute("gen_ai.request.model", MODEL_NAME)
        span.set_attribute("gen_ai.tool.definitions", json.dumps([TOOL]))
        span.set_attribute("gen_ai.input.messages", json.dumps(messages[1:]))
        answer = None
        for _ in range(max_steps):
            stats["steps"] += 1
            text, u = chat(llm, messages, system)
            stats["in_tok"] += u["prompt_tokens"]; stats["out_tok"] += u["completion_tokens"]
            messages.append({"role": "assistant", "content": text})
            obj = parse(text)
            if obj is None:
                stats["parse_failures"] += 1
                messages.append({"role": "user", "content": "That was not valid JSON. Reply with JSON only."})
                continue
            if "answer" in obj:
                answer = str(obj["answer"]); break
            if obj.get("tool") == TOOL["name"]:
                stats["tool_calls"] += 1
                result, err = run_tool(obj.get("args", {}))
                if err:
                    stats["tool_errors"] += 1
                    messages.append({"role": "user", "content": f"TOOL ERROR: {err}"})
                else:
                    messages.append({"role": "user", "content": f"TOOL RESULT: {result}"})
                continue
            stats["parse_failures"] += 1
            messages.append({"role": "user", "content": "Unknown reply. Use the tool or answer."})
        span.set_attribute("gen_ai.output.messages", json.dumps([{"role": "assistant", "content": answer}]))
        span.set_attribute("gen_ai.usage.input_tokens", stats["in_tok"])
        span.set_attribute("gen_ai.usage.output_tokens", stats["out_tok"])
        span.set_attribute("gen_ai.usage.total_tokens", stats["in_tok"] + stats["out_tok"])
        return answer, stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", default="v1", choices=["v1", "v2", "v3"])
    ap.add_argument("--cases", default="cases.json")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    sentry_sdk.init(dsn=os.environ["SENTRY_DSN"], traces_sample_rate=1.0,
                    release=f"when-posted@{a.version}", environment="challenge",
                    _experiments={"agent_setup_complete": True})
    llm = Llama(model_path=MODEL_PATH, n_ctx=4096, n_threads=os.cpu_count(), verbose=False)
    cases = json.load(open(a.cases))
    rows = []
    for c in cases:
        with sentry_sdk.start_span(name=f"when-posted {a.version}", attributes={"sentry.op": "agent.run"}) as tx:
            tx.set_attribute("gen_ai.conversation.id", f"{a.version}-{c['id']}")
            t0 = time.time()
            ans, st = run_agent(llm, c["question"], a.version)
            dt = time.time() - t0
            ok = grade(ans, c["expect"])
            tx.set_attribute("correct", ok); tx.set_attribute("case", c["id"])
        rows.append({"id": c["id"], "ok": ok, "answer": ans, "expect": c["expect"], "sec": round(dt, 2), **st})
        print(json.dumps(rows[-1]))
    sentry_sdk.flush()
    if a.out:
        json.dump(rows, open(a.out, "w"), indent=1)


def grade(ans, expect):
    if ans is None:
        return False
    a = ans.lower()
    if expect == "no_time":
        return any(k in a for k in ("no time", "no_time", "does not carry", "doesn't carry", "carries no", "cannot", "can't", "not encode", "no timestamp"))
    return expect[:16] in ans.replace(" ", "T")  # YYYY-MM-DDTHH:MM


if __name__ == "__main__":
    main()
