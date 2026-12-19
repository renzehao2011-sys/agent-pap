# T7 context adapter (spike)

This is the T23 host-adapter spike, not the full T7 port.

It currently:

- archives durable `tool/result` events per DSH session in memory, with stable
  `§E<n>§` pointers rebuilt from the session log;
- excludes this tool's own results from the archive (via the callId → tool name
  map from `tool/call`), so search/report calls cannot feed back into search;
- reads pressure from DSH's `tokenMeter.contextPressure` and uses T7's
  execute threshold (65%) / force threshold (85%);
- at the **force** band, replaces old surface tool results outside the
  protection window with `[T7 dropped §E<n>§]` placeholders;
- registers a `t7_context` tool with `search`, `expand`, `stats`, `drop`, and
  `flush` actions; `drop` queues tags for the next execute band, while
  `flush` performs the protected force reclaim immediately.

Not implemented in this spike:

- execute-band automatic reclaim queue;
- historian / p1–p4 compartments;
- vector search;
- persistence beyond the session log plus in-memory derived cache;
- any attempt to rewrite user/assistant messages.

The plugin is deliberately fail-open: every host callback catches its own
errors so a T7 failure does not wedge a turn.

Installed config: `reclaim=true` (automatic force-band reclaim is on; the
execute-band queue is not yet implemented). `config.protectTokens` is an optional
test override for the protection budget; omit it to use T7's default window.
