import assert from 'node:assert/strict'
import test from 'node:test'

import {
  Archive,
  DEFAULT_POLICY,
  pressureBand,
  protectionTokens,
} from '../core.js'
import { apply } from '../index.js'

function toolResult(seq, text, callId) {
  return {
    seq,
    type: 'tool/result',
    data: {
      message: {
        ...(callId === undefined ? {} : { toolCallId: callId }),
        content: [{ type: 'text', text }],
      },
    },
  }
}

const PAD = 'x'.repeat(4000)

function makeSession(eventCount) {
  const events = []
  for (let i = 0; i < eventCount; i += 1) {
    events.push(toolResult(i, `alpha output ${i} ${PAD}`))
  }
  const surface = { nodes: events.map(event => event.seq) }
  return {
    id: 's1',
    events,
    surface,
    snapshotEvents: () => events,
    append(type, data, options) {
      const seq = events.length
      events.push({ seq, type, data })
      if (options?.surfaceOp?.op === 'replace') {
        const at = surface.nodes.indexOf(options.surfaceOp.startSeq)
        if (at >= 0) surface.nodes.splice(at, 1, seq)
      }
      return { seq }
    },
  }
}

function makeCtx(reading) {
  const listeners = {}
  const tools = []
  const ctx = {
    logger: { info() {}, warn() {} },
    tokenMeter: { contextPressure: () => reading },
    on(name, listener) {
      listeners[name] = listener
      return () => { delete listeners[name] }
    },
    effect(fn) {
      const dispose = fn()
      return () => dispose?.()
    },
    tools: {
      register(tool) {
        tools.push(tool)
        return () => {}
      },
    },
  }
  return { ctx, listeners, tools }
}

test('pressure thresholds and protection window match T7 defaults', () => {
  assert.equal(DEFAULT_POLICY.executeThreshold, 65)
  assert.equal(pressureBand(65_000, 100_000).band, 'execute')
  assert.equal(pressureBand(85_000, 100_000).band, 'force')
  assert.equal(pressureBand(null, 100_000).band, 'defer')
  assert.equal(pressureBand(90_000, null).knownWindow, false)
  assert.equal(protectionTokens(128_000), 8_000)
  assert.equal(protectionTokens(null), null)
})

test('archive search returns snippet + pointer and exact expand', () => {
  const archive = new Archive()
  assert.equal(archive.ingest(0, 'alpha beta').id, 1)
  assert.equal(archive.ingest(1, 'gamma').id, 2)
  const result = archive.search('alpha')
  assert.equal(result.total, 1)
  assert.equal(result.hits[0].pointer, '§E1§')
  assert.match(result.hits[0].snippet, /alpha/)
  assert.equal(archive.expand('§E1§'), 'alpha beta')
  assert.equal(archive.expand('1'), 'alpha beta')
  const none = archive.search('missing')
  assert.equal(none.total, 0)
})

test('force band drops old tool results outside protection and keeps raw expandable', async () => {
  const session = makeSession(10)
  const { ctx, listeners, tools } = makeCtx({
    pressureTokens: 90_000,
    contextWindow: 100_000,
  })
  apply(ctx, { reclaim: true })
  const preStep = listeners['agent/pre-step']
  assert.equal(typeof preStep, 'function')
  const decision = await preStep(
    { agent: { session }, messages: [], turn: 1, step: 1 },
    async () => ({ kind: 'enter', messages: [] }),
  )
  assert.equal(decision.kind, 'enter')
  const dropped = session.events
    .filter(event => event.type === 'tool/result')
    .map(event => event.data.message.content[0].text)
    .filter(text => text.startsWith('[T7 dropped '))
  assert.equal(dropped.length, 2)
  assert.ok(dropped.includes('[T7 dropped §E1§]'))
  assert.ok(dropped.includes('[T7 dropped §E2§]'))
  assert.equal(session.surface.nodes.length, 10)

  const tool = tools.find(candidate => candidate.name === 't7_context')
  assert.ok(tool)
  const expanded = await tool.execute(
    { action: 'expand', tag: '§E1§' },
    { agent: { session } },
  )
  assert.equal(expanded.text, `alpha output 0 ${PAD}`)
  const searched = await tool.execute(
    { action: 'search', query: 'alpha' },
    { agent: { session } },
  )
  assert.match(searched.text, /§E1§/)
  const stats = await tool.execute({ action: 'stats' }, { agent: { session } })
  assert.match(stats.text, /10 entries/)
})

test('t7_context results do not feed back into the archive', async () => {
  const session = makeSession(0)
  session.id = 's2'
  session.events.push(
    { seq: 0, type: 'tool/call', data: { callId: 'c1', name: 't7_context' } },
    toolResult(1, 'T7 search "T7" — 1 hit(s)', 'c1'),
    { seq: 2, type: 'tool/call', data: { callId: 'c2', name: 'bash' } },
    toolResult(3, 'real bash output', 'c2'),
  )
  session.surface.nodes = [1, 3]
  const { ctx, listeners, tools } = makeCtx({ pressureTokens: 1_000, contextWindow: 100_000 })
  apply(ctx, { reclaim: true })
  await listeners['agent/pre-step'](
    { agent: { session }, messages: [], turn: 1, step: 1 },
    async () => ({ kind: 'enter', messages: [] }),
  )
  const tool = tools.find(candidate => candidate.name === 't7_context')
  const own = await tool.execute({ action: 'search', query: 'T7' },
    { agent: { session } })
  assert.match(own.text, /no hits/)
  const real = await tool.execute({ action: 'search', query: 'bash' },
    { agent: { session } })
  assert.match(real.text, /§E1§/)
})

test('t7_context flush performs the protected force reclaim immediately', async () => {
  const session = makeSession(10)
  session.id = 's3'
  const { ctx, listeners, tools } = makeCtx({
    pressureTokens: 1_000,
    contextWindow: 100_000,
  })
  apply(ctx, { reclaim: true })
  await listeners['agent/pre-step'](
    { agent: { session }, messages: [], turn: 1, step: 1 },
    async () => ({ kind: 'enter', messages: [] }),
  )
  const tool = tools.find(candidate => candidate.name === 't7_context')
  const result = await tool.execute({ action: 'flush' }, { agent: { session } })
  assert.match(result.text, /0 queued and 2 force/)
})

test('t7_context drop queues until the execute band', async () => {
  const session = makeSession(10)
  session.id = 's4'
  const reading = {
    pressureTokens: 1_000,
    contextWindow: 100_000,
  }
  const { ctx, listeners, tools } = makeCtx(reading)
  apply(ctx, { reclaim: true })
  const preStep = listeners['agent/pre-step']
  await preStep(
    { agent: { session }, messages: [], turn: 1, step: 1 },
    async () => ({ kind: 'enter', messages: [] }),
  )
  const tool = tools.find(candidate => candidate.name === 't7_context')
  const queued = await tool.execute(
    { action: 'drop', tags: '§E1§,§E2§' },
    { agent: { session } },
  )
  assert.match(queued.text, /queued 2 tag\(s\)/)
  const stillDefer = await tool.execute({ action: 'stats' }, { agent: { session } })
  assert.match(stillDefer.text, /pending 2/)
  reading.pressureTokens = 70_000
  await preStep(
    { agent: { session }, messages: [], turn: 2, step: 1 },
    async () => ({ kind: 'enter', messages: [] }),
  )
  const placeholders = session.events
    .map(event => event.data?.message?.content?.[0]?.text)
    .filter(text => text?.startsWith('[T7 dropped '))
  assert.equal(placeholders.length, 2)
  const after = await tool.execute({ action: 'stats' }, { agent: { session } })
  assert.match(after.text, /pending 0/)
})

test('t7_context results do not consume protection slots', async () => {
  const session = makeSession(9)
  session.id = 's5'
  for (let i = 0; i < 8; i += 1) {
    const callId = `t7-${i}`
    session.events.push(
      { seq: session.events.length, type: 'tool/call',
        data: { callId, name: 't7_context' } },
      toolResult(session.events.length + 1, `T7 report ${i}`, callId),
    )
  }
  session.surface.nodes = session.events.map(event => event.seq)
  const { ctx, listeners } = makeCtx({
    pressureTokens: 90_000,
    contextWindow: 100_000,
  })
  apply(ctx, { reclaim: true })
  await listeners['agent/pre-step'](
    { agent: { session }, messages: [], turn: 1, step: 1 },
    async () => ({ kind: 'enter', messages: [] }),
  )
  const placeholders = session.events
    .map(event => event.data?.message?.content?.[0]?.text)
    .filter(text => text?.startsWith('[T7 dropped '))
  assert.equal(placeholders.length, 1)
})
