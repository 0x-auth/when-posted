
*This is a submission for the [Sentry Agent Tracing Challenge](https://dev.to/challenges/sentry-2026-12-02).*

## What I Built

`when-posted` answers one question: when was this message posted? You give it a Slack, X/Twitter, Discord, Gmail, Reddit or UUID link, and it tells you the time.

Most of those IDs carry their creation time inside them, so the answer is exact. Some don't (Reddit IDs, UUIDv4), and then the right answer is "no time".

- The model is Qwen2.5-1.5B-Instruct, Q4_K_M, running on a 2-core CPU through llama.cpp. No API.
- The tool is [threadcoord](https://github.com/0x-auth/thread-mathematics), which decodes the timestamp from an ID.
- There are 20 test cases with known answers. Some include distractors, such as an order number or a phone number sitting next to the real ID.

A 1.5B model is a good subject because it fails in many different ways, and each way leaves a different shape in a trace.

## Demo

![when-posted v2 vs v3, real run replayed at 6x](https://dev-to-uploads.s3.us-east-2.amazonaws.com/uploads/articles/jux75kcp42j3ggj1mcfr.gif)

The recording is a real run, sped up 6x. It shows v2 and v3 on the same inputs.

## Code

{% github 0x-auth/when-posted %}

## How I Traced My Agent with Sentry

There's no framework, so the spans are manual. They follow the `gen_ai` conventions from the [manual instrumentation docs](https://docs.sentry.io/platforms/python/agent-tracing/manual-instrumentation/):

```
when-posted v3                         agent.run, tagged case + correct
└─ invoke_agent when-posted            gen_ai.invoke_agent
   ├─ chat qwen2.5-1.5b-instruct       gen_ai.chat
   └─ execute_tool decode_message_time gen_ai.execute_tool
```

**On `chat` spans:**

- `gen_ai.request.model` and `gen_ai.response.model`
- `gen_ai.input.messages` and `gen_ai.output.messages`
- `gen_ai.system_instructions`
- `gen_ai.usage.input_tokens`, `output_tokens` and `total_tokens`
- the finish reason
- `gen_ai.output.type=json` when output is constrained

**On `execute_tool` spans:**

- `gen_ai.tool.name` and `gen_ai.tool.call.arguments`
- `gen_ai.tool.call.result`
- error status, `sentry.status.message` and `error.type` when the tool throws

**On every run:**

- a `gen_ai.conversation.id` such as `v2-c09`
- a release of `when-posted@v1`, `@v2` or `@v3`, so versions can be compared side by side

```python
with sentry_sdk.start_span(name=f"chat {MODEL_NAME}",
                           attributes={"sentry.op": "gen_ai.chat"}) as span:
    span.set_attribute("gen_ai.request.model", MODEL_NAME)
    span.set_attribute("gen_ai.input.messages", json.dumps(messages[1:]))
    r = llm.create_chat_completion(messages=messages, **kw)
    span.set_attribute("gen_ai.usage.input_tokens", r["usage"]["prompt_tokens"])
    span.set_attribute("gen_ai.usage.output_tokens", r["usage"]["completion_tokens"])
```

One gotcha: sentry-sdk 3.x dropped `start_transaction` and the `op=` argument. A span's op is now the `sentry.op` attribute.

## What the Traces Showed

All three versions use the same model, seed and 20 cases:

| version | correct | parse failures | tokens | wall time |
|---|---|---|---|---|
| v1: plain prompt | 5/20 | 1 | 9,307 | 112 s |
| v2: strict JSON prompt + regex hints | 8/20 | 19 | 18,081 | 194 s |
| v3: schema-constrained choice, tool result is the answer | **20/20** | **0** | **2,790** | **84 s** |

**v1: the tool span that wasn't there.** In 6 of 20 traces, `invoke_agent` had a single `chat` child and no `execute_tool`. The model answered with a confident, made-up timestamp. No error was raised. The only sign was the missing span.

**v2: a stricter prompt made it worse.** I tightened the prompt to "exactly one line of JSON" and added regex-extracted candidate IDs. The score went from 5 to 8, but tokens doubled. The traces showed a loop:

1. `chat`: the model calls the tool, with correct JSON.
2. `execute_tool`: it returns the right time.
3. `chat`: the model answers in prose ("The message was sent on October 31, 2025…").
4. My agent counts that as a parse failure and asks for JSON again.
5. `chat`: the model calls the tool again.
6. The run hits 4 steps and returns nothing.

The answer was correct at step 3, and my own retry logic threw it away. There were 19 parse failures across 20 runs, and in the cases I opened, they came right after a successful tool call.

One trace stood out:

- `execute_tool` result: `2023-11-30T07:38:30.604000+00:00`
- next `chat` output: `"The ID carries no time."`

That sentence is copied word for word from my system prompt ("If the tool returned no_time, answer that the ID carries no time"). The model wasn't reading the tool result. It was matching the instruction.

**The fix (v3).** The traces separated what the model does well from what it does badly:

- Choosing which ID in a message to decode: good. This is where the distractor cases live.
- Restating a result in a required format: bad.

So v3 has one `chat` call, constrained by a JSON schema through llama.cpp's grammar support. `platform` is an enum, and `id` is an enum over the regex candidates. The tool's result is returned as the answer, and the model never restates it.

The result is one `chat` span and one `execute_tool` span per run. That's 20/20, with 85% fewer tokens than v2.

**A caveat on scoring.** The grader needs the ISO timestamp (or `no_time`) in the answer. Some v2 prose answers had the right date in words ("August 21, 2023, at 2:36 PM") and were marked wrong. I kept the strict grading, because the point of the agent is output that code can use. Under lenient grading v2 would score a few points higher, and it would still use twice the tokens.

## Traces and Screenshots

**Tokens per release.** This is `sum(gen_ai.usage.total_tokens)` on `invoke_agent` spans, grouped by release. v3 shows 2.9K rather than 2,790 because it includes one extra run I sent later to check ingestion.

![Total tokens by release: v2 18K, v1 9.3K, v3 2.9K](https://dev-to-uploads.s3.us-east-2.amazonaws.com/uploads/articles/4hw0khqu3ay1889ymnnj.png)

**The v2 loop.** Under one `invoke_agent` you can see chat, tool, chat, chat, tool, chat, tool. The selected `chat` span came right after a correct tool result, and it answered in prose. My agent rejected that answer and started over.

![v2 trace: repeated chat and execute_tool spans, the selected chat output is a correct answer in prose](https://dev-to-uploads.s3.us-east-2.amazonaws.com/uploads/articles/xtj4nmgxsd6421csd9vz.png)

**The copied instruction (v2-c09).** The input to this `chat` span ends with the correct tool result:

![v2-c09 chat input ending with TOOL RESULT: 2023-11-30T07:38:30](https://dev-to-uploads.s3.us-east-2.amazonaws.com/uploads/articles/htwr5t3dfqz0jzvyol9c.png)

The output of the same span is a line from the system prompt:

![v2-c09 chat output: The ID carries no time.](https://dev-to-uploads.s3.us-east-2.amazonaws.com/uploads/articles/oi4lyy0k5r760ukf3ilt.png)

**v3.** Every run has the same shape: one `chat`, one `execute_tool`. This one is the distractor case (an order number sitting next to the Slack link), and the tool got the right ID:

![v3 trace: invoke_agent with one chat and one execute_tool, tool input id 1702000000.123456](https://dev-to-uploads.s3.us-east-2.amazonaws.com/uploads/articles/tsvp7j7ikkmki6ez51zr.png)


## Bonus

- **Broken tool calls:** v1 traces with no `execute_tool` child at all. These are hallucinated answers that raise no error, and the missing span is the only evidence.
- **Wasted tokens:** v2 used 18,081 tokens for 8 correct answers. v3 used 2,790 for 20. The waste was re-calling a tool whose result the agent already had.
- **Conversations:** every run carries `gen_ai.conversation.id`, so `v2-c01` and `v3-c01` can be opened side by side.
