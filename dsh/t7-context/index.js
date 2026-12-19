// T23 spike：把 T7 的“工具结果归档 / 压力带 / force 回收 / search+expand”
// 接到 DSH 的 agent/pre-step、session/event 与 tools 服务上。
//
// 这版只处理 tool/result，不运行 historian；force 带只 drop 保护窗口外的
// 工具结果，保留最新 protectedCount 条及保护 token 窗口内的内容。
import { randomUUID } from 'node:crypto'
import {
  Archive,
  DEFAULT_POLICY,
  contentText,
  isPlaceholder,
  pressureBand,
  protectionTokens,
} from './core.js'

export const name = 'agent-pap-t7-context'
export const inject = ['tools', 'tokenMeter']

const archives = new Map()

function log(ctx, level, message) {
  try {
    const logger = ctx?.logger
    if (logger && typeof logger[level] === 'function') logger[level](message)
  } catch {
    // diagnostics must never break the turn
  }
}

function toolResultText(event) {
  if (event?.type !== 'tool/result') return ''
  const data = event.data ?? {}
  const content = data.message?.content ?? data.content
  return contentText(content)
}

function stateFor(session) {
  let state = archives.get(session.id)
  if (state !== undefined) return state
  state = { archive: new Archive(), seen: new Set(), calls: new Map(), pending: new Set() }
  archives.set(session.id, state)
  try {
    for (const event of session.snapshotEvents?.() ?? []) ingest(state, event)
  } catch (error) {
    console.warn(`T7: initial archive replay failed: ${String(error)}`)
  }
  return state
}

function ingest(state, event) {
  if (event?.type === 'tool/call') {
    const callId = event.data?.callId
    if (callId !== undefined) state.calls.set(callId, event.data?.name)
    return
  }
  if (event?.type !== 'tool/result' || state.seen.has(event.seq)) return
  const callId = event.data?.message?.toolCallId
  const toolName = callId === undefined ? undefined : state.calls.get(callId)
  const text = toolResultText(event)
  state.seen.add(event.seq)
  if (toolName === 't7_context') return
  if (text.length > 0) state.archive.ingest(event.seq, text)
}

function surfaceToolNodes(session, state) {
  const events = new Map((session.snapshotEvents?.() ?? []).map(event => [event.seq, event]))
  const nodes = []
  for (const seq of session.surface?.nodes ?? []) {
    if (state !== undefined && !state.archive.bySeq.has(seq)) continue
    const event = events.get(seq)
    const text = toolResultText(event)
    if (text.length > 0 && !isPlaceholder(text)) nodes.push({ seq, text })
  }
  return nodes
}

function readReading(ctx, session) {
  let projection = {}
  try {
    projection = ctx?.tokenMeter?.contextPressure?.(session) ?? {}
  } catch {
    projection = {}
  }
  const tokens = projection.pressureTokens ?? projection.projectedTokens ?? null
  return pressureBand(tokens, projection.contextWindow)
}

function replaceToolResult(session, seq, pointer) {
  const original = (session.snapshotEvents?.() ?? []).find(
    event => event.seq === seq && event.type === 'tool/result')
  if (original === undefined) return false
  const data = original.data ?? {}
  const message = data.message
  if (message === undefined) return false
  session.append('tool/result', {
    ...data,
    message: {
      ...message,
      content: [{ type: 'text', text: `[T7 dropped ${pointer}]` }],
    },
  }, {
    surfaceOp: { op: 'replace', startSeq: seq, endSeq: seq },
    sourceEventSeqs: [seq],
  })
  return true
}

function protectionBudget(reading, protectOverride) {
  return protectOverride ?? (reading.knownWindow
    ? protectionTokens(reading.window) ?? 0 : 0)
}

function protectedSeqs(nodes, state, reading, protectOverride) {
  const budget = protectionBudget(reading, protectOverride)
  const protectedSet = new Set()
  let used = 0
  for (let i = 0; i < nodes.length; i += 1) {
    const node = nodes[nodes.length - 1 - i]
    const entry = state.archive.bySeq.get(node.seq)
    const tokens = entry?.tokens ?? Math.max(1, Math.ceil(node.text.length / 4))
    if (i >= DEFAULT_POLICY.protectedCount && used + tokens > budget) break
    protectedSet.add(node.seq)
    used += tokens
  }
  return protectedSet
}

function reclaimQueued(ctx, session, state, reading, protectOverride = null) {
  const nodes = surfaceToolNodes(session, state)
  if (nodes.length === 0 || state.pending.size === 0) return 0
  const protectedSet = protectedSeqs(nodes, state, reading, protectOverride)
  const bySeq = new Map(nodes.map(node => [node.seq, node]))
  let dropped = 0
  for (const seq of [...state.pending]) {
    const node = bySeq.get(seq)
    if (node === undefined) {
      state.pending.delete(seq)
      continue
    }
    if (protectedSet.has(seq)) continue
    const entry = state.archive.bySeq.get(seq)
    if (entry === undefined) {
      state.pending.delete(seq)
      continue
    }
    try {
      if (replaceToolResult(session, seq, entry.pointer)) {
        dropped += 1
        state.pending.delete(seq)
      }
    } catch (error) {
      log(ctx, 'warn', `T7: queued drop failed at seq ${seq}: ${error}`)
    }
  }
  if (dropped > 0) log(ctx, 'info', `T7: execute band dropped ${dropped} queued tool result(s)`)
  return dropped
}

function reclaimForce(ctx, session, state, reading, protectOverride = null) {
  const nodes = surfaceToolNodes(session, state)
  if (nodes.length <= DEFAULT_POLICY.protectedCount) return 0
  const protectedSet = protectedSeqs(nodes, state, reading, protectOverride)
  let dropped = 0
  for (const node of nodes) {
    if (protectedSet.has(node.seq)) continue
    const entry = state.archive.bySeq.get(node.seq)
    if (entry === undefined) continue
    try {
      if (replaceToolResult(session, node.seq, entry.pointer)) {
        dropped += 1
        state.pending.delete(node.seq)
      }
    } catch (error) {
      log(ctx, 'warn', `T7: force drop failed at seq ${node.seq}: ${error}`)
    }
  }
  if (dropped > 0) log(ctx, 'info', `T7: force band dropped ${dropped} tool result(s)`)
  return dropped
}

function searchText(result) {
  if (result.total === 0) return `T7: no hits for "${result.query}".`
  const lines = [`T7 search "${result.query}" — ${result.total} hit(s)`]
  for (const hit of result.hits) {
    lines.push(`${hit.pointer} [${hit.kind}] ${hit.snippet}`)
  }
  if (result.omitted.length > 0) lines.push(`omitted: ${result.omitted.join(' ')}`)
  lines.push('Expand one with t7_context action="expand" tag="§E<n>§".')
  return lines.join('\n')
}

function makeTool(ctx, protectOverride = null) {
  return {
    name: 't7_context',
    description:
      'Search or expand T7-archived tool results. Use after a T7 dropped placeholder '
      + 'or when earlier tool output may help. Search returns pointer + snippet; expand '
      + 'returns the exact original text. drop queues tags for the next execute band; '
      + 'flush performs the protected force reclaim now.',
    parameters: {
      type: 'object',
      properties: {
        action: { type: 'string', enum: ['search', 'expand', 'stats', 'drop', 'flush'] },
        query: { type: 'string', description: 'Search words.' },
        tag: { type: 'string', description: 'Pointer such as §E1§.' },
        tags: { type: 'string', description: 'Comma-separated pointers for drop.' },
      },
      required: ['action'],
      additionalProperties: false,
    },
    output: {
      schema: {
        type: 'object',
        properties: { text: { type: 'string' } },
        required: ['text'],
        additionalProperties: false,
      },
      render: (_args, value) => [{ type: 'text', text: value?.text ?? '' }],
    },
    async execute(args, exec) {
      const session = exec?.agent?.session
      if (session === undefined) return { text: 'T7: no active session.' }
      const action = args?.action
      try {
        const state = stateFor(session)
        if (action === 'search') {
          if (typeof args?.query !== 'string' || args.query.trim().length === 0) {
            return { text: 'T7: search needs a non-empty query.' }
          }
          return { text: searchText(state.archive.search(args.query,
            { limit: 5, budgetTokens: 1500 })) }
        }
        if (action === 'expand') {
          return { text: state.archive.expand(args?.tag) }
        }
        if (action === 'stats') {
          const stats = state.archive.stats()
          const reading = readReading(ctx, session)
          return {
            text: `T7 archive: ${stats.entries} entries / ~${stats.tokens} tokens; `
              + `pending ${state.pending.size}; pressure ${reading.percent}% (${reading.band}).`,
          }
        }
        if (action === 'drop') {
          const rawTags = String(args?.tags ?? args?.tag ?? '').trim()
          const tags = rawTags.split(/[,\s]+/).filter(Boolean)
          if (tags.length === 0) return { text: 'T7: drop needs one or more tags.' }
          const queued = []
          const unknown = []
          for (const tag of tags) {
            const entry = state.archive.lookup(tag)
            if (entry === undefined) {
              unknown.push(tag)
              continue
            }
            state.pending.add(entry.seq)
            queued.push(entry.pointer)
          }
          const lines = []
          if (queued.length > 0) {
            lines.push(`T7: queued ${queued.length} tag(s) for the next execute band: `
              + queued.join(' '))
          }
          if (unknown.length > 0) lines.push(`T7: no such tag(s): ${unknown.join(' ')}`)
          return { text: lines.join('\n') || 'T7: nothing queued.' }
        }
        if (action === 'flush') {
          const reading = readReading(ctx, session)
          const queued = reclaimQueued(ctx, session, state, reading, protectOverride)
          const dropped = reclaimForce(ctx, session, state, reading, protectOverride)
          return {
            text: `T7: manual flush dropped ${queued} queued and ${dropped} force `
              + 'tool result(s) outside the protection window.',
          }
        }
        return { text: `T7: unknown action ${String(action)}.` }
      } catch (error) {
        return { text: `T7: ${error instanceof Error ? error.message : String(error)}` }
      }
    },
  }
}

export function apply(ctx, config = {}) {
  const reclaimEnabled = config?.reclaim === true
  const protectOverride = Number.isFinite(config?.protectTokens)
    ? Math.max(0, Math.trunc(config.protectTokens)) : null
  const record = (name, listener) => {
    const dispose = ctx.on(name, listener)
    if (typeof ctx.effect === 'function') ctx.effect(() => dispose)
    return dispose
  }

  record('session/event', (session, event) => {
    try {
      const state = stateFor(session)
      ingest(state, event)
    } catch (error) {
      log(ctx, 'warn', `T7: archive event failed: ${error}`)
    }
  })

  record('session/disposed', session => {
    if (session?.id !== undefined) archives.delete(session.id)
  })

  record('agent/pre-step', async (payload, next) => {
    const decision = await next()
    if (decision.kind !== 'enter') return decision
    try {
      const session = payload?.agent?.session
      if (session === undefined) return decision
      const state = stateFor(session)
      for (const event of session.snapshotEvents?.() ?? []) ingest(state, event)
      const reading = readReading(ctx, session)
      if (reclaimEnabled && reading.band === 'execute') {
        reclaimQueued(ctx, session, state, reading, protectOverride)
      } else if (reclaimEnabled && reading.band === 'force') {
        reclaimQueued(ctx, session, state, reading, protectOverride)
        reclaimForce(ctx, session, state, reading, protectOverride)
      }
    } catch (error) {
      log(ctx, 'warn', `T7: pre-step failed: ${error}`)
    }
    return decision
  })

  if (ctx.tools && typeof ctx.tools.register === 'function') {
    const tool = makeTool(ctx, protectOverride)
    const register = () => ctx.tools.register(tool)
    try {
      if (typeof ctx.effect === 'function') ctx.effect(register)
      else register()
    } catch (error) {
      log(ctx, 'warn', `T7: t7_context tool registration failed: ${error}`)
    }
  }
}
