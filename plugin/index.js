/**
 * dsh-caigamer —— 把「菜玩社区小游戏自动打」接成 DSH 工具。
 *
 * 三个工具：扫雷 / 五子棋 / 象棋。真正的引擎和读盘在 lib/caigamer_bots 里（Python），
 * 这里只负责把它当一个子进程喊起来，并把结果压成一行 JSON。
 *
 * 前提：Edge 开着 CDP 调试端口，并且已经登录菜玩社区。
 */
import { spawn } from 'node:child_process'
import { existsSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

export const name = 'caigamer'
export const inject = ['tools']

const PLUGIN_DIR = dirname(fileURLToPath(import.meta.url))
const RUNNER = join(PLUGIN_DIR, 'lib', 'runner.py')

/** 返回值统一成纯文本对象，宿主只吃无损 JSON */
const textOutput = {
  schema: { type: 'object', properties: {}, additionalProperties: true },
  render: (_args, value) => [{
    type: 'text',
    text: typeof value === 'string' ? value : JSON.stringify(value, null, 2),
  }],
}

/** 本地等价于宿主的 defineTool：只补一条 object 必须有 additionalProperties 的校验 */
function defineTool(spec) {
  const check = (schema, where) => {
    if (!schema || typeof schema !== 'object') return
    if (schema.type === 'object' && schema.additionalProperties === undefined) {
      throw new Error(`defineTool(${spec.name}): ${where} 是 object 却没写 additionalProperties`)
    }
    for (const [k, v] of Object.entries(schema.properties || {})) check(v, `${where}.properties.${k}`)
  }
  check(spec.parameters, 'parameters')
  check(spec.output?.schema, 'output.schema')
  return spec
}

/** 找 Python：配置优先，其次常见解释器，最后退回 PATH 里的 python */
function pickPython(configured) {
  const candidates = [
    configured,
    process.env.CAIGAMER_PYTHON,
    'C:\\Users\\36251\\.dsh\\douyin-duty\\.venv\\Scripts\\python.exe',
    'py',
    'python',
  ].filter(Boolean)
  for (const c of candidates) {
    if (c === 'py' || c === 'python') return c
    if (existsSync(c)) return c
  }
  return 'python'
}

/** 跑一次 runner.py，参数用临时文件传（免得被 shell 的引号折腾） */
function runRunner(python, payload, timeoutMs) {
  return new Promise((resolvePromise) => {
    let tmpDir
    try {
      tmpDir = mkdtempSync(join(tmpdir(), 'dsh-caigamer-'))
      const argFile = join(tmpDir, 'args.json')
      writeFileSync(argFile, JSON.stringify(payload), 'utf8')
      const child = spawn(python, [RUNNER, '@' + argFile], {
        cwd: PLUGIN_DIR,
        windowsHide: true,
        env: { ...process.env, PYTHONIOENCODING: 'utf-8' },
      })
      let out = ''
      let err = ''
      let done = false
      const finish = (value) => {
        if (done) return
        done = true
        try { if (tmpDir) rmSync(tmpDir, { recursive: true, force: true }) } catch { /* 清理失败不影响结果 */ }
        resolvePromise(value)
      }
      const timer = setTimeout(() => {
        try { child.kill() } catch { /* 已经退了 */ }
        finish({ ok: false, error: `超时（${timeoutMs / 1000}s）` })
      }, timeoutMs)

      child.stdout.on('data', (d) => { out += d.toString('utf8') })
      child.stderr.on('data', (d) => { err += d.toString('utf8') })
      child.on('error', (e) => {
        clearTimeout(timer)
        finish({ ok: false, error: `起不来 Python（${python}）：${e.message}` })
      })
      child.on('close', () => {
        clearTimeout(timer)
        const line = out.trim().split('\n').filter(Boolean).pop()
        if (!line) return finish({ ok: false, error: (err || '没有输出').slice(-800) })
        try {
          finish(JSON.parse(line))
        } catch {
          finish({ ok: false, error: '输出不是 JSON', raw: line.slice(0, 400) })
        }
      })
    } catch (e) {
      try { if (tmpDir) rmSync(tmpDir, { recursive: true, force: true }) } catch { /* ignore */ }
      resolvePromise({ ok: false, error: String(e?.message ?? e) })
    }
  })
}

export function apply(ctx, config = {}) {
  const python = pickPython(config.pythonPath)
  const cdp = config.cdpUrl || 'http://127.0.0.1:9743'
  const timeoutMs = Math.max(15000, Number(config.timeoutSeconds || 300) * 1000)

  const tool = (spec) => ctx.effect(() => ctx.tools.register(defineTool({
    ...spec,
    output: textOutput,
    async execute(args) {
      const input = args && typeof args === 'object' ? args : {}
      return runRunner(python, { ...spec.args(input), cdp }, timeoutMs)
    },
  })))

  tool({
    name: 'cg_probe',
    description: '看菜玩社区的自动打程序能不能连上浏览器：返回当前的标签页列表。CDP 没开或没登录时先调它。',
    args: () => ({ cmd: 'probe' }),
    parameters: { type: 'object', properties: {}, additionalProperties: false },
  })

  tool({
    name: 'cg_minesweeper',
    description: '自动打一局扫雷。默认初级；会先清掉站点存的残局再开局。也可以打多局，赢一局就停。',
    args: (a) => ({
      cmd: 'minesweeper',
      difficulty: a.difficulty || '初级',
      rounds: a.rounds || 1,
    }),
    parameters: {
      type: 'object',
      properties: {
        difficulty: { type: 'string', enum: ['初级', '中级', '高级'], description: '难度，默认初级。高级里有死结必须赌，输是正常的。' },
        rounds: { type: 'integer', minimum: 1, maximum: 20, description: '最多打几局，默认 1；中途赢了就停。' },
      },
      additionalProperties: false,
    },
  })

  tool({
    name: 'cg_gomoku_move',
    description: '五子棋走一手：读盘、算一手、落子。轮到对方时会返回 waiting，不会硬下。',
    args: (a) => ({ cmd: 'gomoku', dryRun: a.dryRun === true }),
    parameters: {
      type: 'object',
      properties: {
        dryRun: { type: 'boolean', description: 'true 只算不落子，用来看它想走哪。' },
      },
      additionalProperties: false,
    },
  })

  tool({
    name: 'cg_xiangqi_move',
    description: '中国象棋走一手（执红）。按时间自动迭代加深（depth=0 不设层数上限）；轮到对方会返回 waiting。',
    args: (a) => ({
      cmd: 'xiangqi',
      depth: a.depth === undefined ? 0 : a.depth,
      seconds: a.seconds || 4,
      dryRun: a.dryRun === true,
    }),
    parameters: {
      type: 'object',
      properties: {
        depth: { type: 'integer', minimum: 0, maximum: 20, description: '最多搜索层数，默认 0 = 不设上限、按 seconds 自动加深（推荐）。' },
        seconds: { type: 'number', minimum: 1, maximum: 30, description: '每步思考时间上限（秒），默认 4。' },
        dryRun: { type: 'boolean', description: 'true 只算不落子。' },
      },
      additionalProperties: false,
    },
  })
}
