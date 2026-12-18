# when-posted

A small local agent that answers "when was this message posted?" from a Slack, X/Twitter, Discord, Gmail, Reddit or UUID link. Every model call, tool call and token count is traced in Sentry with the `gen_ai.*` span conventions.

The model is Qwen2.5-1.5B-Instruct (Q4_K_M GGUF), running on CPU through llama.cpp. The tool is [`threadcoord`](https://github.com/0x-auth/thread-mathematics), which decodes the timestamp packed inside an ID. It returns `no_time` for IDs that don't contain one.

## Results on 20 cases (same model, same seed)

| version | correct | parse failures | tool calls | answers with no tool call | tokens | wall time |
|---|---|---|---|---|---|---|
| v1: naive prompt | 5 / 20 | 1 | 14 | 6 | 9,307 | 112 s |
| v2: strict JSON prompt + regex hints | 8 / 20 | 19 | 28 | 2 | 18,081 | 194 s |
| v3: JSON-schema decoding, tool result is the answer | **20 / 20** | **0** | 20 | 0 | **2,790** | **84 s** |

Raw per-case output is in `results/`.

## What the traces showed

**v1.** In 6 of 20 cases there was no `execute_tool` span under `invoke_agent`: the model made up a timestamp without calling the tool. In other cases the tool returned the right time, and the model's next `chat` span threw it away ("The message was not sent.").

**v2.** The strict prompt made things worse, which a score alone would not have explained. The chat spans showed a loop:

1. The model calls the tool correctly.
2. The tool returns the right time.
3. The model replies in prose instead of JSON.
4. The agent counts that as a parse failure and asks for JSON again.
5. The model calls the tool again, and the run ends after 4 steps with no answer.

One trace showed the tool returning `2023-11-30T07:38:30Z` and the model answering "The ID carries no time.", copied word for word from its own instructions. Tokens doubled while accuracy barely moved.

**The fix (v3).** The traces showed the model was good at one thing (choosing which ID in the message to decode) and bad at another (restating the result in a format).

- The single `chat` call is now constrained by a JSON schema. `platform` is an enum. When the regex finds candidate IDs, `id` is an enum over those candidates.
- The tool's output is returned as the answer. The model never has to restate it.

The result is one chat span and one tool span per run, no parse failures, and the right ID picked even when a phone number or order number is in the message.

## Run

```bash
pip install -r requirements.txt
huggingface-cli download Qwen/Qwen2.5-1.5B-Instruct-GGUF qwen2.5-1.5b-instruct-q4_k_m.gguf --local-dir models
export SENTRY_DSN=...   # your project's DSN
python agent.py --version v3 --out results/v3.json
```

## Span layout

```
when-posted v3                      (agent.run, tagged case + correct)
└─ invoke_agent when-posted         (gen_ai.invoke_agent: tool definitions, input/output, total tokens)
   ├─ chat qwen2.5-1.5b-instruct    (gen_ai.chat: messages, system prompt, usage, finish reason, output.type=json)
   └─ execute_tool decode_message_time  (gen_ai.execute_tool: arguments, result; error status + error.type on failure)
```

Each run gets a `gen_ai.conversation.id` such as `v3-c13`, and a release of the form `when-posted@v1|v2|v3`, so the versions can be compared side by side in Sentry.
