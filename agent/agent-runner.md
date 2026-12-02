# Agent Runner

Agent Runner is the runtime engine that executes tool_loop_agent calls.

## Dashboard location

Agent Runner configuration is **not** a standalone model-provider page — it is embedded in
each configuration profile (#9821). Logs / traces / conversation management / data are
consolidated under **Data & Logs**. Plugin-side Context APIs below are unchanged.

## Plugin-Side Access

```python
# Get current session's agent runner
runner = self.context.get_using_agent_runner(umo)

# Get by ID
runner = self.context.get_agent_runner_by_id(runner_id)
```

## Programmatic turns — `ctx.agent.run_turn()`

```python
run = await self.context.agent.run_turn(
    umo=event.unified_msg_origin,
    input_message=[TextPart(text="summarise today")],
    send_to_user=False,
)
```

`session_id` is a deprecated alias for `conversation_id`; passing both with different values
raises `ValueError`.

Reading the run: use `await run.get_session()` — its snapshot carries `state`
(`idle` / `queued` / `running` / `closed`), `ref`, `pending_turn_count` and `active_turn_id`.
The older `run.session` property is deprecated; code that still reads it keeps working but
will not get the live snapshot.

### Two rules that bite inside LLM tools

- **Never wait on a queued turn in your own session.** That turn is waiting for the current
  tool call to finish, so awaiting it deadlocks. Submit (`follow_up()`) and return, or use
  `steer()`.
- **`steer()` returns `None` when rejected.** A non-`None` return is an `InputReceipt`; the
  input only counts once that receipt is awaited and resolves true. Rejected input is **not**
  queued for later, so a fire-and-forget `steer()` can silently lose the user's instruction.
- **Background calls have no source event.** Permissions then resolve as *member*; a
  `source_event` from another UMO is rejected outright.

## Chat Provider Interface

Agent Runner provides a `ChatProvider` interface for LLM calls. Feature availability depends on the underlying provider and AstrBot version.
