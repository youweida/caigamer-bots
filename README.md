# 菜玩社区小游戏自动打

给 [菜玩社区](https://bbs.caigamer.cn) 上的三个小游戏写的自动程序：**扫雷**、**五子棋**、**中国象棋**。

不是脚本录制，是正经写了引擎和读盘逻辑：

- **扫雷**：约束推理到不动点 + 前沿穷举 + 按全局雷数加权的概率猜雷。初级稳定 ~80%，中级 ~66%（剩下那次失败是死结，必须赌）。
- **五子棋**：一招评估 + 双威胁，能稳定赢站内「困难」AI。
- **中国象棋**：完整走法生成（马腿、象眼、炮翻山、将帅照面）+ 负极大值搜索 + 吃子延伸。**能下完整局，但打不过站内「中等」AI**，原因写在下面。

## 成绩

菜玩社区 **五子棋 · 全站排行三档全是第 1**（只统计 AI 对弈的胜利最快记录）：

| 简单 | 中等 | 困难 |
| --- | --- | --- |
| ![简单榜](docs/rank-simple.png) | ![中等榜](docs/rank-medium.png) | ![困难榜](docs/rank-hard.png) |
| **00:03**（原纪录 00:12） | **00:02**（原纪录 00:10） | **00:03**（原纪录 00:12） |

最近战绩（全是胜利）：

![最近战绩](docs/recent-wins.png)

| 项目 | 结果 |
| --- | --- |
| 五子棋 · 简单 / 中等 / 困难 | **三榜第 1**：00:03 / 00:02 / 00:03 |
| 扫雷 · 初级 | 10/10 全胜，单局 3–8 秒 |
| 扫雷 · 中级 | 约 2/3（其余是死结，必须赌） |
| 中国象棋 · 中等 | 能下完整局，打不过 |

五子棋能压到 2~3 秒，靠的不是算得快，而是**等得少**。整局 53 手，绝大部分时间在等站点响应，引擎每步只花几毫秒。三个提速手段：

1. 轮询压到 20 ms、落子后 30 ms 就回读
2. 落子**不走 Playwright 的可点击性检查**，直接页面内 `element.click()`（每手省几十毫秒）
3. 选难度后回读校验，避免被默认值盖掉而白跑一局

**关于计时**：页面右下角那个计时器是本地 `setInterval` 刷的，窗口切到后台会被浏览器节流，显示的数偏小；**榜单只认服务端自己算的时长**（站方代码原话：`用时由服务端从这一刻算起，排行榜只认服务端的数`）。所以别看页面显示 2 秒就以为能破纪录 —— 以榜单为准。

**关于难度**：站方三档确实不同，worker 里 `getTimeConfig` 是：

| 难度 | 搜索深度 | 思考时间 | 搜索宽度 |
| --- | --- | --- | --- |
| 简单 | 4 层 | 2000 ms | 15 |
| 中等 | 6 层 | 3500 ms | 20 |
| 困难 | 8 层 | 6000 ms | 25 |

选难度时有个坑：页面刚加载时下拉框还没被应用接管，直接设会被默认值盖掉（实测选「简单」worker 收到的是 `hard`）。`gomoku_play()` 里现在设完会回读校验，不对就重试。

复现这一局：

```bash
python -m caigamer_bots gomoku --full --level 困难 --turbo --dom
# → 结果：{'result': 'win', 'moves': 53, 'timer': '00:03'}
```

`--turbo` 去掉就退回稳妥模式（每步多等 200 ms），适合边看边调。


## 怎么用

前提：Edge 开着 CDP 调试端口，并且**已经登录**菜玩社区。

```bat
msedge.exe --remote-debugging-port=9743 --user-data-dir=%USERPROFILE%\.caigamer-edge https://bbs.caigamer.cn/minesweeper
```

然后：

```bash
pip install -r requirements.txt
python -m playwright install chromium   # 只用它的 CDP 客户端，不下载浏览器也行

python -m caigamer_bots minesweeper 初级
python -m caigamer_bots minesweeper 中级 --rounds 5
python -m caigamer_bots gomoku
python -m caigamer_bots xiangqi
```

## 测试

```bash
python tests/test_minesweeper_solver.py
```

## 当 DSH 插件装

`plugin/` 是一个可以直接装进 DeepSeek Harness 的 bundle，把上面三个引擎包成 4 个 agent 工具：

| 工具 | 作用 |
| --- | --- |
| `cg_probe` | 看浏览器连没连上、开着哪些标签页 |
| `cg_minesweeper` | 自动打扫雷（可指定难度和局数） |
| `cg_gomoku_move` | 五子棋走一手（`dryRun` 只看不算） |
| `cg_xiangqi_move` | 中国象棋走一手（执红） |

装法二选一：

```bash
# A. 命令行
dsh plugin --profile <你的profile> add link:<本仓库>/plugin

# B. 界面
# 设置 → 插件 → Add plugin → 选本仓库的 plugin 目录
```

装完在 **设置 → 插件** 里能看到「菜玩小游戏自动打」。插件设置里可改 `cdpUrl`（默认 `http://127.0.0.1:9743`）和 `pythonPath`（不填自动找）。

插件本身不含依赖：它用子进程调 `lib/runner.py`，Python 那套代码在 `plugin/lib/caigamer_bots/` 里复制了一份，所以单独装也能跑。

离线跑 120 局随机盘，断言 **“判定安全的格子绝不是雷”**。这个测试抓出过两个真 bug：

1. 推理没到不动点，同一格既被判成安全又被判成雷 → 后来改成每轮重算、雷优先、`safe -= mines`
2. `math.comb` 收到负数直接抛 `ValueError` → 加了 `0 <= left <= len(outside)` 的判断

## 踩过的坑（都在代码注释里）

这些坑不是逻辑问题，是**读页面**的问题，值得记下来：

- 扫雷格子开没开，**不能看 `tabindex`**（那是键盘焦点），要看 `data-ms-cell`；背景色也不稳定
- 数字格要读 `data-ms-cell="number-N"` 里的 N，**不能读文字** —— 动画期间文字是空的，会被当成 0，于是周围一圈全判成安全，必炸
- 高级是 16×30 的矩形盘，按 `sqrt(格子数)` 当正方形算，邻居全错
- 点击落在滚动区外时什么都不会发生，静默失败；要用定位器点击让浏览器自己滚
- 站点会把残局存在 `localStorage['powell-minesweeper:round:v1']`，不清掉就永远接着上次的局

## 象棋为什么打不过「中等」

两个原因，都不是 bug：

1. **会来回倒腾**：没有重复局面惩罚，分数一样它就原地摆子
2. **优势不会收**：搜索只有 3~4 层，残局缺杀法库

想变强的话，优先级是：重复局面惩罚 → 将军/吃子排序 → 更深搜索或开局库。

## 免责

**这是作弊。** 拿它去打真人是欺负人，被站方发现可能封号。仓库里的东西只用于研究自动化和棋类算法，你自己拿它做什么、后果自己担。

## License

MIT
